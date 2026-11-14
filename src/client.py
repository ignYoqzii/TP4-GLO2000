"""\
GLO-2000 Travail pratique 4 - Client 2026
Noms et numéros étudiants:
-
-
"""

import argparse
import getpass
import json
from random import choice
import socket
import sys

import glosocket
import gloutils


class Client:
    """Client pour le serveur mail @glo2000.ca 2026."""

    def __init__(self, destination: str) -> None:
        """
        Prépare et connecte le socket du client `_client_socket`.

        Prépare un attribut `_username` pour stocker le nom d'utilisateur
        courant. Laissé vide quand l'utilisateur n'est pas connecté.
        """
        # Prépare le nom d'utilisateur courant. Vide à l'initialisation.
        self._username: str = ""
        # Prépare et tente la connexion au serveur du socket du client avec IPv4 et TCP.
        # AF_INET = IPv4, SOCK_STREAM = TCP.
        self._client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._client_socket.connect((destination, gloutils.APP_PORT))
        except socket.error as e:
            print(f"Erreur de connexion: {e}")
            sys.exit(1)

    def _register(self) -> None:
        """
        Demande un nom d'utilisateur et un mot de passe et les transmet au
        serveur avec l'entête `AUTH_REGISTER`.

        Si la création du compte s'est effectuée avec succès, l'attribut
        `_username` est mis à jour, sinon l'erreur est affichée.
        """
        # Prépare le message de connexion avec l'entête `AUTH_LOGIN` et le payload de type `AuthPayload`.
        username = input("Entrez un nom d'utilisateur: ")
        password = getpass.getpass("Entrez un mot de passe: ", echo_char="*")
        message: gloutils.GloMessage = {
            "header": gloutils.Headers.AUTH_REGISTER,
            "payload": {
                "username": username,
                "password": password,
            },
        }

        # Transmet le message au serveur. json.dumps() convertit l'objet `GloMessage` en chaîne JSON
        # pour respecter la déclaration de la fonction send_mesg().
        glosocket.send_mesg(self._client_socket, json.dumps(message))

        # Récupère la réponse du serveur. json.loads() reconvertit la chaîne JSON en objet `GloMessage`.
        response = json.loads(glosocket.recv_mesg(self._client_socket))

        if response["header"] == gloutils.Headers.OK:
            # La création du compte a réussi, on met à jour l'attribut `_username` pour indiquer que l'utilisateur est connecté.
            self._username = username
            print(f"Bienvenue, {self._username} !")
        elif response["header"] == gloutils.Headers.ERROR:
            # La création du compte a échoué, on affiche le message d'erreur.
            print(
                f"Erreur de création de compte: {response['payload']['error_message']}"
            )

    def _login(self) -> None:
        """
        Demande un nom d'utilisateur et un mot de passe et les transmet au
        serveur avec l'entête `AUTH_LOGIN`.

        Si la connexion est effectuée avec succès, l'attribut `_username`
        est mis à jour, sinon l'erreur est affichée.
        """
        # Prépare le message de connexion avec l'entête `AUTH_LOGIN` et le payload de type `AuthPayload`.
        username = input("Entrez un nom d'utilisateur: ")
        password = getpass.getpass("Entrez un mot de passe: ", echo_char="*")
        message: gloutils.GloMessage = {
            "header": gloutils.Headers.AUTH_LOGIN,
            "payload": {
                "username": username,
                "password": password,
            },
        }

        # Transmet le message au serveur. json.dumps() convertit l'objet `GloMessage` en chaîne JSON
        # pour respecter la déclaration de la fonction send_mesg().
        glosocket.send_mesg(self._client_socket, json.dumps(message))

        # Récupère la réponse du serveur. json.loads() reconvertit la chaîne JSON en objet `GloMessage`.
        response = json.loads(glosocket.recv_mesg(self._client_socket))

        if response["header"] == gloutils.Headers.OK:
            # La connexion a réussi, on met à jour l'attribut `_username` pour indiquer que l'utilisateur est connecté.
            self._username = username
            print(f"Bienvenue, {self._username} !")
        elif response["header"] == gloutils.Headers.ERROR:
            # La connexion a échoué, on affiche le message d'erreur.
            print(f"Erreur de connexion: {response['payload']['error_message']}")

    def _quit(self) -> None:
        """
        Préviens le serveur de la déconnexion avec l'entête `BYE` et ferme le
        socket du client.
        """
        glosocket.send_mesg(
            self._client_socket, json.dumps({"header": gloutils.Headers.BYE})
        )
        self._client_socket.close()
        print("Déconnexion du serveur.")

    def _read_email(self) -> None:
        """
        Demande au serveur la liste de ses courriels avec l'entête
        `INBOX_READING_REQUEST`.

        Affiche la liste des courriels puis transmet le choix de l'utilisateur
        avec l'entête `INBOX_READING_CHOICE`.

        Affiche le courriel à l'aide du gabarit `EMAIL_DISPLAY`.

        S'il n'y a pas de courriel à lire, l'utilisateur est averti avant de
        retourner au menu principal.
        """

    def _send_email(self) -> None:
        """
        Demande à l'utilisateur respectivement:
        - l'adresse email du destinataire,
        - le sujet du message,
        - le corps du message.

        La saisie du corps se termine par un point seul sur une ligne.

        Transmet ces informations avec l'entête `EMAIL_SENDING`.
        """

    def _check_stats(self) -> None:
        """
        Demande les statistiques au serveur avec l'entête `STATS_REQUEST`.

        Affiche les statistiques à l'aide du gabarit `STATS_DISPLAY`.
        """

    def _logout(self) -> None:
        """
        Préviens le serveur avec l'entête `AUTH_LOGOUT`.

        Met à jour l'attribut `_username`.
        """
        glosocket.send_mesg(
            self._client_socket, json.dumps({"header": gloutils.Headers.AUTH_LOGOUT})
        )
        print(f"Au revoir, {self._username} !")
        # Met à jour l'attribut `_username` pour indiquer que l'utilisateur est déconnecté.
        self._username = ""

    def run(self) -> None:
        """Point d'entrée du client."""
        should_quit = False

        while not should_quit:
            # Si l'utilisateur n'est pas connecté, on lui propose le menu d'authentification.
            if not self._username:
                # Menu d'authentification
                print(gloutils.CLIENT_AUTH_CHOICE)

                choice = int(input("Entrez votre choix [1-3]: "))

                switcher = {
                    1: self._register,
                    2: self._login,
                    3: self._quit,
                }
                switcher.get(
                    choice,
                    lambda: print(
                        "Choix invalide. Veuillez choisir une valeur dans [1-3]."
                    ),
                )()
                should_quit = choice == 3
            else:
                # Menu principal
                print(gloutils.CLIENT_USE_CHOICES)

                choice = int(input("Entrez votre choix [1-4]: "))

                switcher = {
                    1: self._read_email,
                    2: self._send_email,
                    3: self._check_stats,
                    4: self._logout,
                }
                switcher.get(
                    choice,
                    lambda: print(
                        "Choix invalide. Veuillez choisir une valeur dans [1-4]."
                    ),
                )()


# NE PAS ÉDITER PASSÉ CE POINT
# NE PAS ÉDITER PASSÉ CE POINT
# NE PAS ÉDITER PASSÉ CE POINT
# NE PAS ÉDITER PASSÉ CE POINT


def _main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-d",
        "--destination",
        action="store",
        dest="dest",
        required=True,
        help="Adresse IP/URL du serveur.",
    )
    args = parser.parse_args(sys.argv[1:])
    client = Client(args.dest)
    client.run()
    return 0


if __name__ == "__main__":
    sys.exit(_main())
