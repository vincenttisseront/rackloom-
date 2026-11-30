# Appliance Rackloom

Installée depuis l'ISO Rackloom (Ubuntu Server 24.04 LTS, autoinstall).

- Assistant console : `sudo rackloom-setup` (FQDN, réseau, mot de passe de maintenance)
- Premier démarrage : `systemctl status rackloom-firstboot`, `journalctl -u rackloom-firstboot`
- Pile : `systemctl status rackloom` ; Compose `/opt/rackloom/compose/compose.yaml`
- Jeton d'amorçage : `sudo rackloom-token` (tant qu'aucun administrateur n'existe)
- Réinitialiser l'administrateur (e-mail, mot de passe) : `sudo rackloom-admin-reset`
- Changer de nom ou de réseau : `sudo rackloom-setup` puis `sudo rackloom-firstboot --reconfigure`
- Certificat : déposer `/etc/rackloom/tls/admin.crt` et `admin.key`, puis `sudo rackloom-firstboot --reconfigure`
- Secrets PostgreSQL : `/etc/rackloom/secrets/` ; clés applicatives : volumes `rackloom_keys_*` (hors base)
- Journal d'installation : `/var/log/rackloom-install.log`
