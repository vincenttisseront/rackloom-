# Image de construction de l'ISO (iso/build.ps1 sous Windows, ou tout hôte sans
# les outils) : xorriso, gpgv, apt, dpkg-dev et le client Docker, qui parle au
# démon de l'hôte par son socket pour construire et sauver les images.
# Aucun secret ; le socket n'est monté que pour la durée de la construction.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
  && apt-get install -y --no-install-recommends \
    ca-certificates curl git gpg gpgv openssl xorriso dpkg-dev ubuntu-keyring \
    gzip tar gawk coreutils docker.io docker-buildx \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /src
ENTRYPOINT ["bash", "/src/iso/build.sh"]
