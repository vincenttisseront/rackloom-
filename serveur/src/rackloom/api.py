"""Application FastAPI. Source du schéma d'échange."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from rackloom.actions import (
    actions_accueil,
    actions_compte,
    actions_session,
    destination_libelle,
    enveloppe_personne,
    message_sans_role,
)
from rackloom.bandeau import bandeau, demonstration_active
from rackloom.catalogue import catalogue_export, libelle
from rackloom.champs import (
    capacite_indisponible,
    champ_preuve,
    champs_amorcage,
    champs_connexion,
    champs_creation,
    libelle_champ_demande,
    roles_attribuables,
)
from rackloom.comptes import (
    appliance_amorcee,
    attribuer_role,
    authentifier,
    creer_compte,
    creer_premier_compte,
    dernier_admin,
    lister_comptes,
    retirer_compte,
    retirer_role,
    trouver,
    verifier_preuve,
)
from rackloom.configuration import Configuration, charger
from rackloom.demonstration import changer as changer_demonstration
from rackloom.demonstration import etat as etat_demonstration
from rackloom.droits import (
    a_un_role_projet,
    est_admin,
    est_auditeur_global,
    peut_gerer_comptes,
    peut_lire_journal,
    peut_voir_ecran_sans_role,
    peut_voir_liste_projets,
    peut_voir_premiers_pas,
)
from rackloom.erreurs import (
    ErreurMetier,
    droit_insuffisant,
    objet_inexistant,
    session_absente,
)
from rackloom.horloge import Horloge, HorlogeSysteme
from rackloom.integrations import IntegrationsLocales, PortIntegrations
from rackloom.journal import ajouter, lire as lire_entree, lister as lister_journal, serialiser
from rackloom.modeles import Personne, ReglageAppliance
from rackloom.premiers_pas import construire as construire_premiers_pas
from rackloom.projets import construire_liste as construire_liste_projets
from rackloom.schemas import (
    AccueilEchange,
    AmorcageDemande,
    CompteCreationDemande,
    CompteFicheEchange,
    ComptesListeEchange,
    ConnexionDemande,
    DemonstrationDemande,
    EntreeJournal,
    ErreurEchange,
    IdentiteDemande,
    JournalEchange,
    PremiersPasEchange,
    PreuveDemande,
    ProjetsListeEchange,
    RoleDemande,
    SessionEchange,
)
from rackloom.sessions import (
    COOKIE_CSRF,
    COOKIE_SESSION,
    ENTETE_CSRF,
    consommer_csrf_anonyme,
    csrf_session_valide,
    emettre_csrf_anonyme,
    fermer,
    lire_session,
    ouvrir,
)
from rackloom.situation_membre import pour_session as situation_membre
from rackloom.base import session_bd


def _erreur(erreur: ErreurMetier) -> JSONResponse:
    return JSONResponse(status_code=erreur.statut, content=erreur.enveloppe())


def creer_application(
    *,
    configuration: Configuration | None = None,
    horloge: Horloge | None = None,
    integrations: PortIntegrations | None = None,
) -> FastAPI:
    cfg = configuration or charger()
    horloge_app = horloge or HorlogeSysteme()
    integrations_app = integrations or IntegrationsLocales()

    app = FastAPI(
        title="Rackloom",
        version="0.1.0",
        description="Contrat d'échange I01. Les états, libellés et actions sont calculés par le serveur.",
        responses={
            401: {"model": ErreurEchange},
            403: {"model": ErreurEchange},
            404: {"model": ErreurEchange},
            409: {"model": ErreurEchange},
            422: {"model": ErreurEchange},
        },
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.origine_interface],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.configuration = cfg
    app.state.horloge = horloge_app
    app.state.integrations = integrations_app

    @app.exception_handler(ErreurMetier)
    async def _metier(_request: Request, erreur: ErreurMetier) -> JSONResponse:
        return _erreur(erreur)

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, erreur: RequestValidationError) -> JSONResponse:
        nom = None
        for item in erreur.errors():
            loc = item.get("loc") or ()
            if loc:
                nom = str(loc[-1])
                break
        if nom:
            motif = f"Le champ « {libelle_champ_demande(nom)} » est manquant."
        else:
            motif = libelle("motif.saisie_incomplete")
        return JSONResponse(
            status_code=422,
            content={
                "motif": motif,
                "qui_doit_agir": libelle("acteur.personne"),
                "action_suivante": "Compléter le champ.",
            },
        )

    def _csrf_entete(request: Request) -> str | None:
        return request.headers.get(ENTETE_CSRF) or request.headers.get("X-Jeton-CSRF")

    def _exiger_csrf_anonyme(request: Request, session: Any) -> None:
        # Le cookie est envoyé automatiquement : seul l'en-tête prouve l'intention.
        # Le jeton est consommé dès que le contrôle l'accepte.
        jeton = _csrf_entete(request)
        if not consommer_csrf_anonyme(session, horloge_app, cfg, jeton):
            raise ErreurMetier(
                motif=libelle("motif.csrf"),
                qui_doit_agir=libelle("acteur.personne"),
                action_suivante="Recommencer depuis l'écran.",
                statut=403,
            )

    def _lecteur_session(request: Request, session: Any) -> Personne | None:
        jeton = request.cookies.get(COOKIE_SESSION)
        if not jeton:
            return None
        try:
            _ligne, personne = lire_session(
                session, horloge_app, cfg, jeton, toucher=False
            )
        except ErreurMetier:
            return None
        return personne

    def _journaliser_refus(session: Any, personne: Personne, objet: str, detail: str) -> None:
        ajouter(
            session,
            horloge_app,
            action="refusee",
            objet=objet,
            personne=personne,
            detail=detail,
        )

    def _refuser_ecriture_comptes(session: Any, personne: Personne, objet: str) -> None:
        # Hors périmètre, y compris pour l'auditeur : l'objet n'existe pas.
        _journaliser_refus(session, personne, objet, libelle("motif.objet_inexistant"))
        raise objet_inexistant()

    def _refuser_administration_demonstration(session: Any, personne: Personne) -> None:
        _journaliser_refus(
            session,
            personne,
            libelle("objet.appliance"),
            libelle("motif.droit_insuffisant"),
        )
        if est_auditeur_global(personne):
            raise droit_insuffisant(auditeur=True)
        raise objet_inexistant()

    def _session_courante(request: Request, session: Any, *, csrf: bool) -> tuple[Any, Personne]:
        ligne, personne = lire_session(
            session,
            horloge_app,
            cfg,
            request.cookies.get(COOKIE_SESSION),
        )
        if csrf and not csrf_session_valide(ligne, _csrf_entete(request)):
            raise ErreurMetier(
                motif=libelle("motif.csrf"),
                qui_doit_agir=libelle("acteur.personne"),
                action_suivante="Recommencer depuis l'écran.",
                statut=403,
            )
        return ligne, personne

    def _session_ouverte(request: Request, session: Any) -> bool:
        jeton = request.cookies.get(COOKIE_SESSION)
        if not jeton:
            return False
        try:
            lire_session(session, horloge_app, cfg, jeton, toucher=False)
        except ErreurMetier:
            return False
        return True

    def _bandeau(session: Any) -> dict[str, Any] | None:
        return bandeau(demonstration_active(session, integrations_app))

    def _champs_session(session: Any, personne: Personne) -> dict[str, Any]:
        destination = destination_libelle(personne)
        membre_seul = (
            a_un_role_projet(personne)
            and not est_admin(personne)
            and not est_auditeur_global(personne)
        )
        if membre_seul:
            situation = situation_membre(session, personne)
            return {
                "destination": "role_projet",
                "qui_doit_agir": situation["qui_doit_agir"],
                "action_suivante": situation["action_suivante"],
                "texte_attente": situation["texte_attente"],
            }
        return {
            "destination": destination,
            "qui_doit_agir": personne.nom_affiche,
            "action_suivante": destination,
            "texte_attente": None,
        }

    def _poser_cookies(reponse: Response, *, session_jeton: str | None, csrf: str) -> None:
        reponse.set_cookie(COOKIE_CSRF, csrf, httponly=False, samesite="lax", path="/")
        if session_jeton:
            reponse.set_cookie(
                COOKIE_SESSION,
                session_jeton,
                httponly=True,
                samesite="lax",
                path="/",
            )

    def _accueil_corps(session: Any, csrf: str) -> dict[str, Any]:
        amorcee = appliance_amorcee(session)
        actif = demonstration_active(session, integrations_app)
        return {
            "identite_lisible": libelle("appliance.amorcee")
            if amorcee
            else libelle("appliance.non_amorcee"),
            "etat": "amorcee" if amorcee else "non_amorcee",
            "libelle": libelle("appliance.amorcee") if amorcee else libelle("appliance.non_amorcee"),
            "qui_doit_agir": libelle("acteur.personne")
            if amorcee
            else libelle("acteur.premiere_personne"),
            "action_suivante": libelle("suite.se_connecter")
            if amorcee
            else libelle("suite.creer_premier_compte"),
            "actions_offertes": actions_accueil(amorcee=amorcee),
            "sso": capacite_indisponible("capacite.sso"),
            "annuaire": capacite_indisponible("capacite.annuaire"),
            "champs": champs_connexion() if amorcee else champs_amorcage(),
            "bandeau_demonstration": bandeau(actif),
            "niveau_preuve": libelle("preuve.reel_non_verifie"),
            "jeton_csrf": csrf,
            "aucun_ecran_ne_dit_prete": True,
        }

    @app.get("/api/sante")
    def sante() -> dict[str, Any]:
        return {
            "libelle": "Le serveur répond.",
            "aucun_ecran_ne_dit_prete": True,
        }

    @app.get("/api/catalogue")
    def catalogue() -> dict[str, Any]:
        return catalogue_export()

    @app.get("/api/accueil", response_model=AccueilEchange)
    def accueil(request: Request) -> JSONResponse:
        with session_bd() as session:
            if _session_ouverte(request, session):
                # Une session valide garde son jeton CSRF : l'accueil ne le remplace pas.
                csrf = request.cookies.get(COOKIE_CSRF) or ""
                corps = _accueil_corps(session, csrf)
                return JSONResponse(corps)
            csrf = emettre_csrf_anonyme(session, horloge_app)
            corps = _accueil_corps(session, csrf)
        reponse = JSONResponse(corps)
        _poser_cookies(reponse, session_jeton=None, csrf=csrf)
        return reponse

    @app.post("/api/amorcage")
    def amorcage(demande: AmorcageDemande, request: Request) -> JSONResponse:
        with session_bd() as session:
            _exiger_csrf_anonyme(request, session)
            personne = creer_premier_compte(
                session,
                horloge_app,
                nom_affiche=demande.nom_affiche,
                identifiant=demande.identifiant,
                secret=demande.secret_connexion,
                confirmation=demande.confirmation_secret,
            )
            csrf = emettre_csrf_anonyme(session, horloge_app)
            corps = {
                "identite_lisible": personne.nom_affiche,
                "nom_affiche": personne.nom_affiche,
                "etat": "amorcee",
                "libelle": libelle("appliance.amorcee"),
                "qui_doit_agir": personne.nom_affiche,
                "action_suivante": libelle("suite.se_connecter"),
                "actions_offertes": actions_accueil(amorcee=True),
                "niveau_preuve": libelle("preuve.reel_non_verifie"),
                "bandeau_demonstration": _bandeau(session),
                "jeton_csrf": csrf,
            }
        reponse = JSONResponse(corps)
        _poser_cookies(reponse, session_jeton=None, csrf=csrf)
        return reponse

    @app.post("/api/connexion", response_model=SessionEchange)
    def connexion(demande: ConnexionDemande, request: Request) -> JSONResponse:
        with session_bd() as session:
            _exiger_csrf_anonyme(request, session)
            personne = authentifier(
                session,
                horloge_app,
                identifiant=demande.identifiant,
                secret=demande.secret_connexion,
            )
            jeton, csrf, _ligne = ouvrir(session, horloge_app, personne)
            actif = demonstration_active(session, integrations_app)
            champs = _champs_session(session, personne)
            corps = {
                "identite_lisible": personne.nom_affiche,
                "personne": enveloppe_personne(personne),
                "etat": "ouverte",
                "libelle": libelle("session.ouverte"),
                "qui_doit_agir": champs["qui_doit_agir"],
                "action_suivante": champs["action_suivante"],
                "destination": champs["destination"],
                "texte_attente": champs["texte_attente"],
                "actions_offertes": actions_session(personne, demonstration_active=actif),
                "message_sans_role": message_sans_role(personne),
                "bandeau_demonstration": bandeau(actif),
                "niveau_preuve": libelle("preuve.reel_non_verifie"),
                "jeton_csrf": csrf,
                "aucun_ecran_ne_dit_prete": True,
                "champ_preuve": champ_preuve(),
            }
        reponse = JSONResponse(corps)
        _poser_cookies(reponse, session_jeton=jeton, csrf=csrf)
        return reponse

    @app.post("/api/deconnexion")
    def deconnexion(request: Request) -> JSONResponse:
        with session_bd() as session:
            ligne, personne = _session_courante(request, session, csrf=True)
            fermer(session, horloge_app, ligne)
            ajouter(
                session,
                horloge_app,
                action="deconnexion",
                objet=personne.nom_affiche,
                personne=personne,
                detail="La personne n'est plus connectée.",
            )
            csrf = emettre_csrf_anonyme(session, horloge_app)
            corps = _accueil_corps(session, csrf)
        reponse = JSONResponse(corps)
        reponse.delete_cookie(COOKIE_SESSION, path="/")
        _poser_cookies(reponse, session_jeton=None, csrf=csrf)
        return reponse

    @app.get("/api/session", response_model=SessionEchange)
    def session_courante(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=False)
            actif = demonstration_active(session, integrations_app)
            champs = _champs_session(session, personne)
            return {
                "identite_lisible": personne.nom_affiche,
                "personne": enveloppe_personne(personne),
                "etat": "ouverte",
                "libelle": libelle("session.ouverte"),
                "qui_doit_agir": champs["qui_doit_agir"],
                "action_suivante": champs["action_suivante"],
                "destination": champs["destination"],
                "texte_attente": champs["texte_attente"],
                "actions_offertes": actions_session(personne, demonstration_active=actif),
                "message_sans_role": message_sans_role(personne),
                "bandeau_demonstration": bandeau(actif),
                "sso": capacite_indisponible("capacite.sso"),
                "annuaire": capacite_indisponible("capacite.annuaire"),
                "niveau_preuve": libelle("preuve.reel_non_verifie"),
                "aucun_ecran_ne_dit_prete": True,
                "champ_preuve": champ_preuve(),
            }

    @app.post("/api/identite")
    def identite(demande: IdentiteDemande, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            verifier_preuve(session, horloge_app, personne, demande.secret_connexion)
            return {
                "identite_lisible": personne.nom_affiche,
                "etat": "preuve",
                "libelle": libelle("session.preuve"),
                "acceptee_pour_cette_action_seulement": True,
                "qui_doit_agir": personne.nom_affiche,
                "action_suivante": "Confirmer l'action, ou abandonner.",
                "actions_offertes": [ {"cle": "confirmer_identite", "libelle": libelle("action.confirmer_identite")} ],
                "niveau_preuve": libelle("preuve.reel_non_verifie"),
            }

    @app.get("/api/premiers-pas", response_model=PremiersPasEchange)
    def premiers_pas(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=False)
            if not peut_voir_premiers_pas(personne):
                raise objet_inexistant()
            actif = demonstration_active(session, integrations_app)
            corps = construire_premiers_pas(
                integrations_app,
                demonstration_active=actif,
                projets_existants=0,
                horloge=horloge_app,
            )
            corps["actions_offertes"] = actions_session(personne, demonstration_active=actif)
            corps["bandeau_demonstration"] = bandeau(actif)
            return corps

    @app.get("/api/projets", response_model=ProjetsListeEchange)
    def projets(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=False)
            if not peut_voir_liste_projets(personne):
                raise objet_inexistant()
            actif = demonstration_active(session, integrations_app)
            corps = construire_liste_projets(demonstration_active=actif)
            corps["actions_offertes"] = actions_session(personne, demonstration_active=actif)
            corps["bandeau_demonstration"] = bandeau(actif)
            return corps

    def _compte_ou_404(session: Any, reference: str) -> Personne:
        personne = trouver(session, reference)
        if personne is None:
            raise objet_inexistant()
        return personne

    def _exiger_lecture_comptes(personne: Personne) -> None:
        # Hors administrateur, y compris l'auditeur : l'objet n'existe pas.
        # Une lecture n'ajoute pas d'entrée au journal.
        if not peut_gerer_comptes(personne):
            raise objet_inexistant()

    @app.get("/api/comptes", response_model=ComptesListeEchange)
    def comptes(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=False)
            _exiger_lecture_comptes(personne)
            actif = demonstration_active(session, integrations_app)
            liste = []
            for cible in lister_comptes(session):
                fiche = enveloppe_personne(cible)
                fiche["actions_offertes"] = actions_compte(
                    personne, cible, dernier_admin=dernier_admin(session, cible)
                )
                liste.append(fiche)
            return {
                "identite_lisible": libelle("ecran.comptes"),
                "etat": "liste",
                "libelle": libelle("ecran.comptes"),
                "qui_doit_agir": libelle("acteur.administrateur"),
                "action_suivante": libelle("suite.attribuer_role"),
                "actions_offertes": actions_session(personne, demonstration_active=actif),
                "comptes": liste,
                "roles_projet": {
                    "libelle": libelle("motif.role_projet"),
                    "capacite": libelle("capacite.non_disponible"),
                },
                "bandeau_demonstration": bandeau(actif),
                "niveau_preuve": libelle("preuve.reel_non_verifie"),
                "aucun_ecran_ne_dit_prete": True,
                "champs_creation": champs_creation(),
                "champ_preuve": champ_preuve(),
                "roles_attribuables": roles_attribuables(),
            }

    @app.post("/api/comptes")
    def creer(demande: CompteCreationDemande, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            if not peut_gerer_comptes(personne):
                _refuser_ecriture_comptes(session, personne, "Comptes")
            cree = creer_compte(
                session,
                horloge_app,
                personne,
                nom_affiche=demande.nom_affiche,
                identifiant=demande.identifiant,
                secret=demande.secret_connexion,
                confirmation=demande.confirmation_secret,
            )
            fiche = enveloppe_personne(cree)
            fiche["actions_offertes"] = actions_compte(
                personne, cree, dernier_admin=dernier_admin(session, cree)
            )
            fiche["bandeau_demonstration"] = _bandeau(session)
            return fiche

    @app.get("/api/comptes/{reference}", response_model=CompteFicheEchange)
    def lire_compte(reference: str, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=False)
            _exiger_lecture_comptes(personne)
            cible = _compte_ou_404(session, reference)
            fiche = enveloppe_personne(cible)
            fiche["actions_offertes"] = actions_compte(
                personne, cible, dernier_admin=dernier_admin(session, cible)
            )
            fiche["roles_projet"] = {
                "libelle": libelle("motif.role_projet"),
                "capacite": libelle("capacite.non_disponible"),
            }
            fiche["bandeau_demonstration"] = _bandeau(session)
            fiche["champ_preuve"] = champ_preuve()
            fiche["roles_attribuables"] = roles_attribuables()
            return fiche

    @app.post("/api/comptes/{reference}/retrait")
    def retrait_compte(reference: str, demande: PreuveDemande, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            if not peut_gerer_comptes(personne):
                _refuser_ecriture_comptes(session, personne, "Comptes")
            cible = _compte_ou_404(session, reference)
            retire = retirer_compte(
                session, horloge_app, personne, cible, demande.secret_connexion
            )
            fiche = enveloppe_personne(retire)
            fiche["actions_offertes"] = []
            fiche["bandeau_demonstration"] = _bandeau(session)
            return fiche

    @app.post("/api/comptes/{reference}/roles")
    def ajout_role(reference: str, demande: RoleDemande, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            if not peut_gerer_comptes(personne):
                _refuser_ecriture_comptes(session, personne, "Rôles")
            cible = _compte_ou_404(session, reference)
            maj = attribuer_role(
                session,
                horloge_app,
                personne,
                cible,
                role=demande.role,
                portee=demande.portee,
                secret=demande.secret_connexion,
            )
            fiche = enveloppe_personne(maj)
            fiche["actions_offertes"] = actions_compte(
                personne, maj, dernier_admin=dernier_admin(session, maj)
            )
            fiche["bandeau_demonstration"] = _bandeau(session)
            return fiche

    @app.post("/api/comptes/{reference}/roles/retrait")
    def retrait_role(reference: str, demande: RoleDemande, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            if not peut_gerer_comptes(personne):
                _refuser_ecriture_comptes(session, personne, "Rôles")
            cible = _compte_ou_404(session, reference)
            maj = retirer_role(
                session,
                horloge_app,
                personne,
                cible,
                role=demande.role,
                portee=demande.portee,
                secret=demande.secret_connexion,
            )
            fiche = enveloppe_personne(maj)
            fiche["actions_offertes"] = actions_compte(
                personne, maj, dernier_admin=dernier_admin(session, maj)
            )
            fiche["bandeau_demonstration"] = _bandeau(session)
            return fiche

    def _exiger_journal(personne: Personne) -> None:
        if peut_lire_journal(personne):
            return
        raise objet_inexistant()

    @app.get("/api/journal", response_model=JournalEchange)
    def journal(
        request: Request,
        personne: str | None = None,
        action: str | None = None,
        projet: str | None = None,
        depuis: str | None = None,
        jusqu_a: str | None = None,
        periode: str | None = None,
    ) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, acteur = _session_courante(request, session, csrf=False)
            _exiger_journal(acteur)
            corps = lister_journal(
                session,
                horloge_app,
                personne=personne,
                action=action,
                projet=projet,
                depuis=_parse_date(depuis),
                jusqu_a=_parse_date(jusqu_a),
                periode=periode,
                lecteur=acteur,
            )
            actif = demonstration_active(session, integrations_app)
            offertes = [
                {"cle": "filtrer", "libelle": libelle("action.filtrer")},
                {"cle": "voir_detail", "libelle": libelle("action.voir_detail")},
                {"cle": "se_deconnecter", "libelle": libelle("action.se_deconnecter")},
            ]
            if est_admin(acteur):
                deja = {action["cle"] for action in offertes}
                for action in actions_session(acteur, demonstration_active=actif):
                    if action["cle"] not in deja:
                        offertes.append(action)
                        deja.add(action["cle"])
            corps["actions_offertes"] = offertes
            corps["bandeau_demonstration"] = bandeau(actif)
            corps["aucun_ecran_ne_dit_prete"] = True
            return corps

    @app.get("/api/journal/{reference}", response_model=EntreeJournal)
    def journal_detail(reference: str, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, acteur = _session_courante(request, session, csrf=False)
            _exiger_journal(acteur)
            entree = lire_entree(session, reference)
            if entree is None:
                raise objet_inexistant()
            corps = serialiser(entree, detail=True, lecteur=acteur)
            corps["actions_offertes"] = [
                {"cle": "consulter_journal", "libelle": libelle("action.consulter_journal")}
            ]
            corps["bandeau_demonstration"] = _bandeau(session)
            return corps

    def _journal_interdit(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, acteur = _session_courante(request, session, csrf=True)
            if not peut_lire_journal(acteur):
                _journaliser_refus(
                    session,
                    acteur,
                    libelle("journal.ecran"),
                    libelle("motif.objet_inexistant"),
                )
                raise objet_inexistant()
            ajouter(
                session,
                horloge_app,
                action="refusee",
                objet=libelle("journal.ecran"),
                personne=acteur,
                detail=libelle("motif.journal_ajout_seul"),
            )
            raise ErreurMetier(
                motif=libelle("motif.journal_ajout_seul"),
                qui_doit_agir=libelle("acteur.personne"),
                action_suivante="Lire l'entrée.",
                statut=403,
            )

    @app.put("/api/journal", operation_id="interdire_modification_liste_journal")
    def journal_interdire_put_liste(request: Request) -> dict[str, Any]:
        return _journal_interdit(request)

    @app.patch("/api/journal", operation_id="interdire_correction_liste_journal")
    def journal_interdire_patch_liste(request: Request) -> dict[str, Any]:
        return _journal_interdit(request)

    @app.delete("/api/journal", operation_id="interdire_effacement_liste_journal")
    def journal_interdire_delete_liste(request: Request) -> dict[str, Any]:
        return _journal_interdit(request)

    @app.put("/api/journal/{reference}", operation_id="interdire_modification_entree_journal")
    def journal_interdire_put_entree(reference: str, request: Request) -> dict[str, Any]:
        return _journal_interdit(request)

    @app.patch("/api/journal/{reference}", operation_id="interdire_correction_entree_journal")
    def journal_interdire_patch_entree(reference: str, request: Request) -> dict[str, Any]:
        return _journal_interdit(request)

    @app.delete("/api/journal/{reference}", operation_id="interdire_effacement_entree_journal")
    def journal_interdire_delete_entree(reference: str, request: Request) -> dict[str, Any]:
        return _journal_interdit(request)

    @app.get("/api/demonstration")
    def demonstration(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            # Le bandeau est lisible avant connexion. Aucune action d'administration hors administrateur.
            lecteur = _lecteur_session(request, session)
            corps = etat_demonstration(session, integrations_app, lecteur=lecteur)
            corps["bandeau_demonstration"] = _bandeau(session)
            return corps

    @app.post("/api/demonstration/activation")
    def demonstration_activation(demande: DemonstrationDemande, request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            if not est_admin(personne):
                _refuser_administration_demonstration(session, personne)
            return changer_demonstration(
                session,
                horloge_app,
                integrations_app,
                personne,
                activer=True,
                secret=demande.secret_connexion,
            )

    @app.post("/api/demonstration/desactivation")
    def demonstration_desactivation(
        demande: DemonstrationDemande, request: Request
    ) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=True)
            if not est_admin(personne):
                _refuser_administration_demonstration(session, personne)
            return changer_demonstration(
                session,
                horloge_app,
                integrations_app,
                personne,
                activer=False,
                secret=demande.secret_connexion,
            )

    @app.get("/api/sans-role")
    def sans_role(request: Request) -> dict[str, Any]:
        with session_bd() as session:
            _ligne, personne = _session_courante(request, session, csrf=False)
            if not peut_voir_ecran_sans_role(personne):
                raise objet_inexistant()
            return {
                "identite_lisible": personne.nom_affiche,
                "etat": "sans_role",
                "libelle": libelle("role.sans_role"),
                "message": libelle("sans_role.message"),
                "qui_doit_agir": libelle("acteur.sans_role"),
                "action_suivante": libelle("suite.s_adresser_admin"),
                "actions_offertes": [
                    {"cle": "se_deconnecter", "libelle": libelle("action.se_deconnecter")}
                ],
                "bandeau_demonstration": _bandeau(session),
                "niveau_preuve": libelle("preuve.reel_non_verifie"),
                "aucun_ecran_ne_dit_prete": True,
            }

    return app


def _parse_date(valeur: str | None) -> datetime | None:
    if not valeur:
        return None
    try:
        return datetime.fromisoformat(valeur.replace("Z", "+00:00"))
    except ValueError:
        return None


app = creer_application()
