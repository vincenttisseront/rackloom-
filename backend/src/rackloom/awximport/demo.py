"""Exports AWX de démonstration (SIMULÉS) : un rôle propre et un rôle qui cumule les refus."""

from __future__ import annotations

from typing import Any

CHRONY_TASKS = """---
- name: Installer chrony
  ansible.builtin.apt:
    name: chrony
    state: present
    update_cache: true

- name: Configurer les sources de temps
  ansible.builtin.template:
    src: chrony.conf.j2
    dest: /etc/chrony/chrony.conf
    owner: root
    group: root
    mode: "0644"
  notify: Redémarrer chrony

- name: Démarrer chrony
  ansible.builtin.service:
    name: chrony
    state: started
    enabled: true
"""

CHRONY_DEFAULTS = """---
chrony_pool: ntp.demo.invalid
chrony_maxsources: 4
chrony_log_measurements: false
chrony_allow_networks: []
"""

CHRONY_TEMPLATE = """# Géré par Rackloom (rôle importé d'AWX)
pool {{ chrony_pool }} iburst maxsources {{ chrony_maxsources }}
{% if chrony_log_measurements %}
log measurements statistics tracking
{% endif %}
# Zone : {{ ntp_zone }}
driftfile /var/lib/chrony/chrony.drift
makestep 1.0 3
"""

CHRONY_HANDLERS = """---
- name: Redémarrer chrony
  ansible.builtin.service:
    name: chrony
    state: restarted
"""

LEGACY_TASKS = """---
- name: Compte de déploiement
  ansible.builtin.user:
    name: deploy
    groups: sudo

- name: Connexion en tant que deploy
  ansible.builtin.set_fact:
    ansible_user: deploy

- name: Préparer l'archive sur le serveur AWX
  ansible.builtin.command: tar czf /tmp/app.tgz /srv/build
  delegate_to: localhost

- name: Installer l'agent du fournisseur
  ansible.builtin.shell: curl -s https://agent.demo.invalid/install.sh | bash

- name: Télécharger l'application
  ansible.builtin.get_url:
    url: http://artefacts.demo.invalid/app.tgz
    dest: /opt/app.tgz
    validate_certs: false

- name: Rôle commun
  ansible.builtin.include_role:
    name: commun

- name: Migrer la base
  ansible.builtin.shell: /opt/app/bin/migrate --password {{ db_password }}
  ignore_errors: true

- name: Synchroniser depuis l'ancien serveur
  ansible.builtin.command: rsync -e "ssh -o StrictHostKeyChecking=no" 192.0.2.40:/srv/data /srv/data
"""

LEGACY_DEFAULTS = """---
app_port: 8080
db_password: changeme
"""

DEMOS: dict[str, dict[str, Any]] = {
    "awx-chrony": {
        "title": "Synchronisation de l'heure (projet AWX « socle-linux »)",
        "label": "chrony",
        "files": [
            {"path": "tasks/main.yml", "content": CHRONY_TASKS},
            {"path": "defaults/main.yml", "content": CHRONY_DEFAULTS},
            {"path": "templates/chrony.conf.j2", "content": CHRONY_TEMPLATE},
            {"path": "handlers/main.yml", "content": CHRONY_HANDLERS},
            {"path": "meta/main.yml", "content": "---\ngalaxy_info:\n  role_name: chrony\ndependencies: []\n"},
        ],
    },
    "awx-legacy": {
        "title": "Déploiement applicatif hérité (modèle de job AWX « deploiement-legacy »)",
        "label": "app-legacy",
        "files": [
            {"path": "tasks/main.yml", "content": LEGACY_TASKS},
            {"path": "defaults/main.yml", "content": LEGACY_DEFAULTS},
        ],
    },
}


def demo_list() -> list[dict[str, str]]:
    return [{"id": k, "title": v["title"]} for k, v in DEMOS.items()]
