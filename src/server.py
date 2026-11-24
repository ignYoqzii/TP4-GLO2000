"""\
GLO-2000 Travail pratique 4 - Serveur 2026
Noms et numéros étudiants:
- Yoan Lévesque (537 387 624)
-
"""

import hashlib
import hmac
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
            self._server_socket.bind(("localhost", gloutils.APP_PORT))
            self._server_socket.listen()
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
        errors = []

        if not payload["username"].isalnum():
            errors.append("Le nom d'utilisateur est invalide.")

        # TODO User doesnt already exists

        # TODO Password is safe enough

        if errors:
            return gloutils.GloMessage(header=gloutils.Headers.ERROR,
                                       payload=gloutils.ErrorPayload(error_message="\n".join(errors)))

        os.mkdir(path=gloutils.SERVER_DATA_DIR + "/" + payload["username"])

        hashed_password = hashlib.sha3_512(payload["password"].encode()).hexdigest()

        with open(gloutils.SERVER_DATA_DIR + "/" + payload["username"] + "/" + gloutils.PASSWORD_FILENAME, "w") as file:
            file.write(hashed_password)

        message = gloutils.GloMessage(header=gloutils.Headers.OK)
        self._logged_users[client_socket] = payload["username"]
        return message


        return gloutils.GloMessage()

    def _login(
        self, client_socket: socket.socket, payload: gloutils.AuthPayload
    ) -> gloutils.GloMessage:
        """
        Vérifie que les données fournies correspondent à un compte existant.

        Si les identifiants sont valides, associe le socket à l'utilisateur et
        retourne un succès, sinon retourne un message d'erreur.
        """
        if not os.path.exists(gloutils.SERVER_DATA_DIR + "/" + payload["username"]):
            error_message = gloutils.GloMessage(header=gloutils.Headers.ERROR,
                                                payload=gloutils.ErrorPayload(error_message="Nom d'utilisateur ou mot de passe invalide."))

        with open(gloutils.SERVER_DATA_DIR + "/" + payload["username"] + "/" + gloutils.PASSWORD_FILENAME, "r") as file:
            password_hash = file.read()
        if password_hash != hashlib.sha3_512(payload["password"].encode()).hexdigest():
            error_message = gloutils.GloMessage(header=gloutils.Headers.ERROR, payload=gloutils.ErrorPayload(error_message="Nom d'utilisateur ou mot de passe invalide."))
            return error_message

        message = gloutils.GloMessage(header=gloutils.Headers.OK)
        self._logged_users[client_socket] = payload["username"] 
        return message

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
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="Utilisateur non authentifié."
                ),
            )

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
                    return gloutils.GloMessage(
                        header=gloutils.Headers.ERROR,
                        payload=gloutils.ErrorPayload(
                            error_message=f"Erreur de lecture du courriel. Le fichier est probablement corrompu."
                        ),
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
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="Utilisateur non authentifié."
                ),
            )

        choice = payload.get("choice", None)
        if type(choice) is not int or choice < 1:
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="Le choix du courriel demandé est invalide."
                ),
            )

        for i, email_file in enumerate(
            sorted(self._user_directory(username).glob("*.json"), reverse=True), start=1
        ):
            if i == choice:
                with open(email_file, "r", encoding="utf-8") as f:
                    try:
                        email_data = json.load(f)
                    except json.JSONDecodeError:
                        return gloutils.GloMessage(
                            header=gloutils.Headers.ERROR,
                            payload=gloutils.ErrorPayload(
                                error_message=f"Erreur de lecture du courriel. Le fichier est probablement corrompu."
                            ),
                        )
                    return gloutils.GloMessage(
                        header=gloutils.Headers.OK,
                        payload=gloutils.EmailContentPayload(**email_data),
                    )

        return gloutils.GloMessage(
            header=gloutils.Headers.ERROR,
            payload=gloutils.ErrorPayload(
                error_message="Le courriel demandé est introuvable."
            ),
        )

    def _get_stats(self, client_socket: socket.socket) -> gloutils.GloMessage:
        """
        Récupère le nombre de courriels et la taille du dossier et des fichiers
        de l'utilisateur associé au socket.
        """
        username = self._logged_users.get(client_socket)
        if not username:
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="Utilisateur non authentifié."
                ),
            )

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
        destination = payload["destination"]
        if not destination:
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="L'adresse courriel du destinataire est manquante."
                ),
            )

        if not destination.endswith(f"@{gloutils.SERVER_DOMAIN}"):
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="L'adresse courriel du destinataire est externe au serveur."
                ),
            )

        user_directory = self._user_directory(destination.split("@")[0])
        destination_exists = user_directory.is_dir()

        with open(
            (
                user_directory
                if destination_exists
                else self._lost_emails_directory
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
            return gloutils.GloMessage(
                header=gloutils.Headers.ERROR,
                payload=gloutils.ErrorPayload(
                    error_message="L'adresse courriel du destinataire n'existe pas. Le courriel a été placé dans le dossier des courriels perdus."
                ),
            )

        return gloutils.GloMessage(header=gloutils.Headers.OK)

    def run(self):
        """Point d'entrée du serveur."""
        waiters = []

        while True:
            # Select readable sockets
            waiters, _, _ = select.select([self._server_socket] + self._client_sockets, [], [])

            for waiter in waiters:
                # Handle sockets
                if waiter == self._server_socket:
                    self._accept_client()

                try:
                    message = json.load(glosocket.recv_mesg(waiter))
                    self._switcher(message, waiter)

                except glosocket.GloSocketError:
                    self._remove_client(waiter)
                    continue

    def _switcher(self, message, client_socket):
        header = gloutils.Headers

        match message["header"]:
            case header.AUTH_LOGIN:
                self._login(client_socket, message["payload"])
            case header.AUTH_LOGOUT:
                self._logout(client_socket)
            case header.AUTH_REGISTER:
                self._create_account(client_socket, message["payload"])
            case header.INBOX_READING_CHOICE:
                self._get_email(client_socket, message["payload"])
            case header.INBOX_READING_REQUEST:
                self._get_email_list(client_socket)
            case header.EMAIL_SENDING:
                self._send_email(message["payload"])
            case header.STATS_REQUEST:
                self._get_stats(client_socket)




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
