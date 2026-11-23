"""\
GLO-2000 Travail pratique 4 - Client 2026
Noms et numéros étudiants:
- Yoan Lévesque (537 387 624)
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


def _read_choice(prompt: str, minimum: int, maximum: int) -> int:
    """
    Fonction utilitaire pour lire un choix de l'utilisateur, le valider et le retourner.
    """
    while True:
        try:
            choice = int(input(f"{prompt} [{minimum}-{maximum}]: "))
            if not (minimum <= choice <= maximum):
                raise ValueError
            return choice
        except ValueError:
            print(
                f"Choix invalide. Veuillez choisir une valeur dans [{minimum}-{maximum}]."
            )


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
        self._client_socket: socket.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._client_socket.connect((destination, gloutils.APP_PORT))
        except socket.error as e:
            print(f"Erreur de connexion: {e}")
            sys.exit(1)

    @property
    def _email_address(self) -> str:
        """
        Construit et retourne l'adresse email complète de l'utilisateur courant.
        Si l'utilisateur n'est pas connecté, retourne une chaîne vide.
        """
        if self._username:
            return f"{self._username}@{gloutils.SERVER_DOMAIN}"
        return ""

    def _exchange_message(self, message: gloutils.GloMessage) -> gloutils.GloMessage:
        """
        Transmet un message au serveur et récupère la réponse. Si la réponse est un message d'erreur, lève une exception.
        """
        # json.dumps convertit le dictionnaire en une chaîne JSON pour respecter
        # la déclaration de type de la fonction glosocket.send_mesg qui attend un str.
        glosocket.send_mesg(self._client_socket, json.dumps(message))

        # Récupère la réponse du serveur et la convertit en dictionnaire `gloutils.GloMessage` avec json.loads.
        response = json.loads(glosocket.recv_mesg(self._client_socket))

        if response["header"] == gloutils.Headers.ERROR:
            raise ValueError(response["payload"]["error_message"])

        return response

    def _authenticate(self, header: gloutils.Headers) -> None:
        """
        Demande un nom d'utilisateur et un mot de passe et les transmet au
        serveur avec l'entête `header`.

        Si l'authentification est effectuée avec succès, l'attribut `_username`
        est mis à jour, sinon l'erreur est affichée.
        """
        username = input("Entrez un nom d'utilisateur: ")
        password = getpass.getpass("Entrez un mot de passe: ", echo_char="*")

        # Transmet les informations d'authentification au serveur et récupère la réponse.
        try:
            response = self._exchange_message(
                gloutils.GloMessage(
                    header=header,
                    payload=gloutils.AuthPayload(
                        username=username,
                        password=password,
                    ),
                )
            )
        except ValueError as e:
            print(f"Erreur d'authentification: {e}")
            return

        if response["header"] == gloutils.Headers.OK:
            self._username = username
            print(f"Bienvenue, {self._username} !")

    def _register(self) -> None:
        """
        Demande un nom d'utilisateur et un mot de passe et les transmet au
        serveur avec l'entête `AUTH_REGISTER`.

        Si la création du compte s'est effectuée avec succès, l'attribut
        `_username` est mis à jour, sinon l'erreur est affichée.
        """
        self._authenticate(gloutils.Headers.AUTH_REGISTER)

    def _login(self) -> None:
        """
        Demande un nom d'utilisateur et un mot de passe et les transmet au
        serveur avec l'entête `AUTH_LOGIN`.

        Si la connexion est effectuée avec succès, l'attribut `_username`
        est mis à jour, sinon l'erreur est affichée.
        """
        self._authenticate(gloutils.Headers.AUTH_LOGIN)

    def _quit(self) -> None:
        """
        Préviens le serveur de la déconnexion avec l'entête `BYE` et ferme le
        socket du client.
        """
        glosocket.send_mesg(
            self._client_socket,
            json.dumps(gloutils.GloMessage(header=gloutils.Headers.BYE)),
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
        # Envoie la demande de lecture de la boîte de réception et récupère la réponse du serveur
        # qui contient le payload de type `EmailListPayload`.
        try:
            response = self._exchange_message(
                gloutils.GloMessage(header=gloutils.Headers.INBOX_READING_REQUEST)
            )
        except ValueError as e:
            print(f"Erreur lors de la récupération de la liste des courriels: {e}")
            return

        email_list = response["payload"]["email_list"]

        if not email_list:
            print("Vous n'avez aucun courriel à lire.")
            return

        for email_summary in email_list:
            print(
                email_summary
            )  # Format `SUBJECT_DISPLAY` déjà appliqué par le serveur.

        choice = _read_choice("Entrez le numéro du courriel à lire", 1, len(email_list))

        # Envoi de la demande de lecture du courriel et récupération de la réponse du serveur
        # qui contient le payload de type `EmailContentPayload`.
        try:
            response = self._exchange_message(
                gloutils.GloMessage(
                    header=gloutils.Headers.INBOX_READING_CHOICE,
                    payload=gloutils.EmailChoicePayload(choice=choice),
                )
            )
        except ValueError as e:
            print(f"Erreur lors de la récupération du courriel: {e}")
            return

        # Affiche le courriel à l'aide du gabarit `EMAIL_DISPLAY`.
        print(
            gloutils.EMAIL_DISPLAY.format(
                sender=response["payload"]["sender"],
                to=response["payload"]["destination"],
                subject=response["payload"]["subject"],
                date=response["payload"]["date"],
                body=response["payload"]["content"],
            )
        )

    def _send_email(self) -> None:
        """
        Demande à l'utilisateur respectivement:
        - l'adresse email du destinataire,
        - le sujet du message,
        - le corps du message.

        La saisie du corps se termine par un point seul sur une ligne.

        Transmet ces informations avec l'entête `EMAIL_SENDING`.
        """

        # ---- Récupérer les informations du courriel
        destination = input("Entrez l'adresse email du destinataire: ")
        subject = input("Entrez un sujet: ")

        print("Entrez le contenu du courriel (terminez la saisie avec un '.' seul sur une ligne):")
        body = ""
        buffer = ""
        while (buffer != ".\n"):
            body += buffer
            buffer = input() + "\n"

        if not body.strip():
            print("Le corps du message ne peut pas être vide. Retour au menu principal.")
            return

        currentTime = gloutils.get_current_utc_time()

        try:
            response = self._exchange_message(gloutils.GloMessage(
                                                header=gloutils.Headers.EMAIL_SENDING,
                                                payload=gloutils.EmailContentPayload(
                                                    sender=self._email_address,
                                                    destination=destination,
                                                    subject=subject,
                                                    date=currentTime,
                                                    content=body
                                                )
                                            ))
        except ValueError as e:
            print(f"Erreur lors de l'envoi du courriel : {e}")
            return


    def _check_stats(self) -> None:
        """
        Demande les statistiques au serveur avec l'entête `STATS_REQUEST`.

        Affiche les statistiques à l'aide du gabarit `STATS_DISPLAY`.
        """
        # Envoie la demande de statistiques et récupère la réponse du serveur
        # qui contient le payload de type `StatsPayload`.
        try:
            response = self._exchange_message(
                gloutils.GloMessage(header=gloutils.Headers.STATS_REQUEST)
            )
        except ValueError as e:
            print(f"Erreur lors de la récupération des statistiques: {e}")
            return

        print(
            gloutils.STATS_DISPLAY.format(
                count=response["payload"]["count"],
                size=response["payload"]["size"],
            )
        )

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

                switcher = {
                    1: self._register,
                    2: self._login,
                    3: self._quit,
                }

                choice = _read_choice("Entrez votre choix", 1, 3)
                switcher[choice]()

                should_quit = choice == 3
            else:
                # Menu principal
                print(gloutils.CLIENT_USE_CHOICES)

                switcher = {
                    1: self._read_email,
                    2: self._send_email,
                    3: self._check_stats,
                    4: self._logout,
                }

                choice = _read_choice("Entrez votre choix", 1, 4)
                switcher[choice]()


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
