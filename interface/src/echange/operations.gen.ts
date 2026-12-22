/* Généré depuis contrat/echange/. Ne pas éditer. */
export type OperationEchange = {
  methode: string;
  chemin: string;
};
export const operations: Record<string, OperationEchange> = {
  "sante_api_sante_get_get__api_sante": { methode: "GET", chemin: "/api/sante" },
  "catalogue_api_catalogue_get_get__api_catalogue": { methode: "GET", chemin: "/api/catalogue" },
  "accueil_api_accueil_get_get__api_accueil": { methode: "GET", chemin: "/api/accueil" },
  "amorcage_api_amorcage_post_post__api_amorcage": { methode: "POST", chemin: "/api/amorcage" },
  "connexion_api_connexion_post_post__api_connexion": { methode: "POST", chemin: "/api/connexion" },
  "deconnexion_api_deconnexion_post_post__api_deconnexion": { methode: "POST", chemin: "/api/deconnexion" },
  "session_courante_api_session_get_get__api_session": { methode: "GET", chemin: "/api/session" },
  "identite_api_identite_post_post__api_identite": { methode: "POST", chemin: "/api/identite" },
  "premiers_pas_api_premiers_pas_get_get__api_premiers_pas": { methode: "GET", chemin: "/api/premiers-pas" },
  "projets_api_projets_get_get__api_projets": { methode: "GET", chemin: "/api/projets" },
  "comptes_api_comptes_get_get__api_comptes": { methode: "GET", chemin: "/api/comptes" },
  "creer_api_comptes_post_post__api_comptes": { methode: "POST", chemin: "/api/comptes" },
  "lire_compte_api_comptes__reference__get_get__api_comptes__reference_": { methode: "GET", chemin: "/api/comptes/{reference}" },
  "retrait_compte_api_comptes__reference__retrait_post_post__api_comptes__reference__retrait": { methode: "POST", chemin: "/api/comptes/{reference}/retrait" },
  "ajout_role_api_comptes__reference__roles_post_post__api_comptes__reference__roles": { methode: "POST", chemin: "/api/comptes/{reference}/roles" },
  "retrait_role_api_comptes__reference__roles_retrait_post_post__api_comptes__reference__roles_retrait": { methode: "POST", chemin: "/api/comptes/{reference}/roles/retrait" },
  "journal_api_journal_get_get__api_journal": { methode: "GET", chemin: "/api/journal" },
  "journal_interdit_api_journal_delete_delete__api_journal": { methode: "DELETE", chemin: "/api/journal" },
  "journal_interdit_api_journal_delete_put__api_journal": { methode: "PUT", chemin: "/api/journal" },
  "journal_interdit_api_journal_delete_patch__api_journal": { methode: "PATCH", chemin: "/api/journal" },
  "journal_detail_api_journal__reference__get_get__api_journal__reference_": { methode: "GET", chemin: "/api/journal/{reference}" },
  "journal_interdit_api_journal__reference__delete_delete__api_journal__reference_": { methode: "DELETE", chemin: "/api/journal/{reference}" },
  "journal_interdit_api_journal__reference__delete_put__api_journal__reference_": { methode: "PUT", chemin: "/api/journal/{reference}" },
  "journal_interdit_api_journal__reference__delete_patch__api_journal__reference_": { methode: "PATCH", chemin: "/api/journal/{reference}" },
  "demonstration_api_demonstration_get_get__api_demonstration": { methode: "GET", chemin: "/api/demonstration" },
  "demonstration_activation_api_demonstration_activation_post_post__api_demonstration_activation": { methode: "POST", chemin: "/api/demonstration/activation" },
  "demonstration_desactivation_api_demonstration_desactivation_post_post__api_demonstration_desactivation": { methode: "POST", chemin: "/api/demonstration/desactivation" },
  "sans_role_api_sans_role_get_get__api_sans_role": { methode: "GET", chemin: "/api/sans-role" },
};
