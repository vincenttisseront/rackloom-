import type { SecretsJeuFige } from "../echange/fige/magasin";

export function secretEcran(): string {
  return crypto.randomUUID();
}

export function secretsDemoEcran(): SecretsJeuFige {
  return {
    admin: secretEcran(),
    auditeur: secretEcran(),
    sansRole: secretEcran(),
  };
}
