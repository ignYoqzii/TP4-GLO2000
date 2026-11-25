"""\
GLO-2000 Travail pratique 4 - Serveur 2026
Noms et numéros étudiants:
- Yoan Lévesque (537 387 624)
- Philippe Dufour (536 996 324)
"""

import hashlib
import hmac
import re
import json
import os
from pathlib import Path
from uuid import uuid4
from datetime import timezone
from email.utils import parsedate_to_datetime
import select
import socket
import sys

import glosocket
import gloutils


class Server:
    """Serveur mail @glo2000.ca 2026.

    On assume que le serveur reçoit des messages de clients qui respectent le protocole défini dans gloutils.py.
    """

    EMAIL_FILENAME_TEMPLATE: str = (
        "{date:%Y%m%dT%H%M%SZ}_{uuid}.json"  # Format de date ISO 8601.
    )

    def __init__(self) -> None:
        """
        Prépare le socket du serveur `_server_socket`
        et le met en mode écoute.

        Prépare les attributs suivants:
        - `_client_sockets` une liste des sockets clients.
        - `_logged_users` un dictionnaire associant chaque
            socket client à un nom d'utilisateur.

        S'assure que les dossiers de données du serveur existent.
        """
        # Initialise la liste de sockets clients et le dictionnaire d'utilisateurs connectés.
        self._client_sockets: list[socket.socket] = []
        self._logged_users: dict[socket.socket, str] = {}
        self._data_directory: Path = (
            Path.home() / "Documents" / gloutils.SERVER_DATA_DIR
        )
        # Assure que le dossier de données ainsi que le dossier des courriels
        # perdus existent, avec `parents=True`.
        Path(self._lost_emails_directory).mkdir(parents=True, exist_ok=True)
        # Prépare le socket du serveur et le met en mode écoute avec IPv4 et TCP.
        self._server_socket: socket.socket = socket.socket(
            socket.AF_INET, socket.SOCK_STREAM
        )
        try:
            self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_socket.bind(("127.0.0.1", gloutils.APP_PORT))
            self._server_socket.listen()
            print("Serveur en écoute...")
        except socket.error as e:
            print(f"Erreur lors de la configuration du socket du serveur: {e}")
            sys.exit(1)

    @property
    def _lost_emails_directory(self) -> Path:
        """Retourne le chemin vers le dossier des courriels perdus."""
        return self._data_directory / gloutils.SERVER_LOST_DIR

    def _user_directory(self, username: str) -> Path:
        """Retourne le chemin vers le dossier de l'utilisateur."""
        return self._data_directory / username

    def cleanup(self) -> None:
        """Ferme toutes les connexions résiduelles."""
        for client_socket in self._client_sockets:
            client_socket.close()
        self._server_socket.close()

    def _accept_client(self) -> None:
        """Accepte un nouveau client."""
        client_socket, _ = self._server_socket.accept()
        self._client_sockets.append(client_socket)

    def _remove_client(self, client_socket: socket.socket) -> None:
        """Retire le client des structures de données et ferme sa connexion."""
        if client_socket in self._client_sockets:
            self._client_sockets.remove(client_socket)
        self._logout(client_socket)
        client_socket.close()

    def _create_account(
        self, client_socket: socket.socket, payload: gloutils.AuthPayload
    ) -> gloutils.GloMessage:
        """
        Crée un compte à partir des données du payload.

        Si les identifiants sont valides, créee le dossier de l'utilisateur,
        associe le socket au nouvel l'utilisateur et retourne un succès,
        sinon retourne un message d'erreur.
        """
        username = payload.get("username", "").lower()
        password = payload.get("password")

        # Vérifie que le nom d'utilisateur ne contient pas de caractères alphanumériques.
        if not username or not username.isalnum():
            raise ValueError("Le nom d'utilisateur est invalide.")

        # Vérifie que le nom d'utilisateur n'existe pas déjà.
        if self._user_directory(username).is_dir():
            raise ValueError("Ce nom d'utilisateur est déjà utilisé.")

        # Vérifie que le mot de passe est robuste.
        if not password or not re.match(
            r"^(?=.*[a-z])(?=.*[A-Z])(?=.*[0-9]).{10,}$", password
        ):
            raise ValueError("Le mot de passe n'est pas assez sécurisé.")

        # Créer le dossier de l'utilisateur.
        self._user_directory(username).mkdir()

        with open(
            self._user_directory(username) / gloutils.PASSWORD_FILENAME, "w"
        ) as file:
            file.write(hashlib.sha3_512(password.encode()).hexdigest())

        # L'utilisateur est maintenant connecté.
        self._logged_users[client_socket] = username

        return gloutils.GloMessage(header=gloutils.Headers.OK)

    def _login(
        self, client_socket: socket.socket, payload: gloutils.AuthPayload
    ) -> gloutils.GloMessage:
        """
        Vérifie que les données fournies correspondent à un compte existant.

        Si les identifiants sont valides, associe le socket à l'utilisateur et
        retourne un succès, sinon retourne un message d'erreur.
        """
        username = payload.get("username", "").lower()
        password = payload.get("password", "")

        is_username_valid = username and self._user_directory(username).is_dir()

        if not is_username_valid:
            raise ValueError("Nom d'utilisateur ou mot de passe incorrect.")

        with open(
            self._user_directory(username) / gloutils.PASSWORD_FILENAME, "r"
        ) as file:
            try:
                is_password_valid = (
                    file.read() == hashlib.sha3_512(password.encode()).hexdigest()
                )
            except (IOError, ValueError):
                raise ValueError("Une erreur est survenue.")

        if not is_password_valid:
            raise ValueError("Nom d'utilisateur ou mot de passe incorrect.")

        # L'utilisateur est maintenant connecté.
        self._logged_users[client_socket] = username

        return gloutils.GloMessage(header=gloutils.Headers.OK)

    def _logout(self, client_socket: socket.socket) -> None:
        """Déconnecte un utilisateur."""
        if client_socket in self._logged_users:
            del self._logged_users[client_socket]

    def _get_email_list(self, client_socket: socket.socket) -> gloutils.GloMessage:
        """
        Récupère la liste des courriels de l'utilisateur associé au socket.
        Les éléments de la liste sont construits à l'aide du gabarit
        SUBJECT_DISPLAY et sont ordonnés du plus récent au plus ancien.

        Une absence de courriel n'est pas une erreur, mais une liste vide.
        """
        username = self._logged_users.get(client_socket)
        # En théorie, cette vérification ne devrait jamais échouer, mais on la fait pour
        # assurer la robustesse du serveur.
        if not username:
            raise ValueError("Utilisateur non authentifié.")

        email_list: list[str] = []
        # On parcourt les fichiers de courriels de l'utilisateur, triés du plus récent au plus ancien,
        # grâce au nom du fichier qui contient la date et l'heure de réception du courriel.
        for i, email_file in enumerate(
            sorted(self._user_directory(username).glob("*.json"), reverse=True), start=1
        ):
            with open(email_file, "r", encoding="utf-8") as f:
                try:
                    email_data = json.load(f)
                except json.JSONDecodeError:
                    raise ValueError(
                        "Erreur de lecture du courriel. Le fichier est probablement corrompu."
                    )
                email_list.append(
                    gloutils.SUBJECT_DISPLAY.format(
                        number=i,
                        sender=email_data.get("sender", "Inconnu"),
                        subject=email_data.get("subject", "Sans objet"),
                        date=email_data.get("date", "Inconnue"),
                    )
                )

        return gloutils.GloMessage(
            header=gloutils.Headers.OK,
            payload=gloutils.EmailListPayload(email_list=email_list),
        )

    def _get_email(
        self, client_socket: socket.socket, payload: gloutils.EmailChoicePayload
    ) -> gloutils.GloMessage:
        """
        Récupère le contenu de l'email dans le dossier de l'utilisateur associé
        au socket.
        """
        username = self._logged_users.get(client_socket)
        if not username:
            raise ValueError("Utilisateur non authentifié.")

        choice = payload.get("choice", None)
        if type(choice) is not int or choice < 1:
            raise ValueError("Le choix du courriel demandé est invalide.")

        for i, email_file in enumerate(
            sorted(self._user_directory(username).glob("*.json"), reverse=True), start=1
        ):
            if i == choice:
                with open(email_file, "r", encoding="utf-8") as f:
                    try:
                        email_data = json.load(f)
                    except json.JSONDecodeError:
                        raise ValueError(
                            "Erreur de lecture du courriel. Le fichier est probablement corrompu."
                        )
                    return gloutils.GloMessage(
                        header=gloutils.Headers.OK,
                        payload=gloutils.EmailContentPayload(**email_data),
                    )

        # Si le courriel n'a pas été trouvé, on retourne une erreur.
        raise ValueError("Le courriel demandé est introuvable.")

    def _get_stats(self, client_socket: socket.socket) -> gloutils.GloMessage:
        """
        Récupère le nombre de courriels et la taille du dossier et des fichiers
        de l'utilisateur associé au socket.
        """
        username = self._logged_users.get(client_socket)
        if not username:
            raise ValueError("Utilisateur non authentifié.")

        return gloutils.GloMessage(
            header=gloutils.Headers.OK,
            payload=gloutils.StatsPayload(
                count=len(list(self._user_directory(username).glob("*.json"))),
                size=sum(
                    f.stat().st_size
                    for f in self._user_directory(username).glob("*.json")
                ),
            ),
        )

    def _send_email(self, payload: gloutils.EmailContentPayload) -> gloutils.GloMessage:
        """
        Détermine si l'envoi est interne ou externe et:
        - Si l'envoi est interne, écris le message tel quel dans le dossier
        du destinataire.
        - Si le destinataire n'existe pas, place le message dans le dossier
        SERVER_LOST_DIR et considère l'envoi comme un échec.
        - Si le destinataire est externe, considère l'envoi comme un échec.

        Retourne un message indiquant le succès ou l'échec de l'opération.
        """
        destination = payload.get("destination", "")
        if not destination:
            raise ValueError("Le destinataire ne peut pas être vide.")

        if not destination.endswith(f"@{gloutils.SERVER_DOMAIN}"):
            raise ValueError(
                "L'adresse courriel du destinataire est externe au serveur."
            )

        username = destination.split("@")[0]

        if not username:
            raise ValueError("Le destinataire ne peut pas être vide.")

        user_directory = self._user_directory(username)
        destination_exists = user_directory.is_dir()

        with open(
            (
                (user_directory if destination_exists else self._lost_emails_directory)
                / self.EMAIL_FILENAME_TEMPLATE.format(
                    date=parsedate_to_datetime(payload["date"]).astimezone(
                        timezone.utc
                    ),
                    uuid=uuid4().hex,
                )
            ),
            "w",
            encoding="utf-8",
        ) as f:
            json.dump(payload, f, ensure_ascii=False, indent=4)

        if not destination_exists:
            raise ValueError(
                "L'adresse courriel du destinataire n'existe pas. Le courriel a été placé dans le dossier des courriels perdus."
            )

        return gloutils.GloMessage(header=gloutils.Headers.OK)

    def _switcher(self, message, client_socket) -> None:
        """Distributeur des appels au serveur. C'est clean."""
        try:
            match message["header"]:
                case gloutils.Headers.AUTH_LOGIN:
                    reply = self._login(client_socket, message["payload"])
                case gloutils.Headers.AUTH_LOGOUT:
                    reply = self._logout(client_socket)
                case gloutils.Headers.AUTH_REGISTER:
                    reply = self._create_account(client_socket, message["payload"])
                case gloutils.Headers.INBOX_READING_CHOICE:
                    reply = self._get_email(client_socket, message["payload"])
                case gloutils.Headers.INBOX_READING_REQUEST:
                    reply = self._get_email_list(client_socket)
                case gloutils.Headers.EMAIL_SENDING:
                    reply = self._send_email(message["payload"])
                case gloutils.Headers.STATS_REQUEST:
                    reply = self._get_stats(client_socket)
                case _:
                    reply = None
        except ValueError as e:
            reply = gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(error_message=str(e)),
            )

        if reply:
            glosocket.send_mesg(client_socket, json.dumps(reply))

    def run(self) -> None:
        """Point d'entrée du serveur."""
        waiters_socket = []

        while True:
            # Sélectionne les sockets prêts à être lus.
            waiters_socket, _, _ = select.select(
                [self._server_socket] + self._client_sockets, [], []
            )

            for waiter_socket in waiters_socket:
                # Gère le socket en attente.
                if waiter_socket == self._server_socket:
                    self._accept_client()
                    continue

                try:
                    message = json.loads(glosocket.recv_mesg(waiter_socket))
                    self._switcher(message, waiter_socket)
                except glosocket.GloSocketError:
                    self._remove_client(waiter_socket)
                    continue


# NE PAS ÉDITER PASSÉ CE POINT
# NE PAS ÉDITER PASSÉ CE POINT
# NE PAS ÉDITER PASSÉ CE POINT
# NE PAS ÉDITER PASSÉ CE POINT


def _main() -> int:
    server = Server()
    try:
        server.run()
    except KeyboardInterrupt:
        server.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(_main())
