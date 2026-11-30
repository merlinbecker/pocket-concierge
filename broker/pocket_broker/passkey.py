"""Passkeys (WebAuthn) für Registrierung und Step-up, über py_webauthn.

Nutzerprüfung (PIN, Biometrie) ist Pflicht. Die Relying Party ist der Hostname der Frontdoor; er wird
beim ersten Passkey festgehalten (``state.rp_id``, ``state.origin``), danach gilt nur noch dieser.
Challenges leben 5 Minuten in der Broker-Sitzung und gelten genau einmal.
"""
import json
import secrets

import webauthn
from webauthn.helpers import bytes_to_base64url, base64url_to_bytes
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

RP_NAME = "Pocket Concierge Broker"
USER_NAME = "broker"
TIMEOUT_MS = 120000


class PasskeyError(Exception):
    pass


def registration_options(rp_id: str, existing: list[str]) -> tuple[dict, bytes]:
    challenge = secrets.token_bytes(32)
    opts = webauthn.generate_registration_options(
        rp_id=rp_id, rp_name=RP_NAME, user_name=USER_NAME, user_display_name="Broker",
        user_id=b"pocket-broker", challenge=challenge, timeout=TIMEOUT_MS,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c)) for c in existing])
    return json.loads(webauthn.options_to_json(opts)), challenge


def verify_registration(credential: dict, challenge: bytes, rp_id: str, origin: str) -> dict:
    try:
        v = webauthn.verify_registration_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=rp_id,
            expected_origin=origin, require_user_verification=True)
    except Exception as e:   # py_webauthn wirft eigene Fehlerklassen; Inhalt ohne Geheimnisse
        raise PasskeyError(f"Registrierung abgelehnt: {type(e).__name__}") from None
    return {"cred_id": bytes_to_base64url(v.credential_id), "public_key": v.credential_public_key,
            "sign_count": v.sign_count}


def authentication_options(rp_id: str, creds: list[str]) -> tuple[dict, bytes]:
    challenge = secrets.token_bytes(32)
    opts = webauthn.generate_authentication_options(
        rp_id=rp_id, challenge=challenge, timeout=TIMEOUT_MS,
        allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c)) for c in creds],
        user_verification=UserVerificationRequirement.REQUIRED)
    return json.loads(webauthn.options_to_json(opts)), challenge


def verify_authentication(credential: dict, challenge: bytes, rp_id: str, origin: str, public_key: bytes,
                          sign_count: int) -> int:
    """Neuer Zähler oder PasskeyError."""
    try:
        v = webauthn.verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=rp_id, expected_origin=origin,
            credential_public_key=public_key, credential_current_sign_count=sign_count,
            require_user_verification=True)
    except Exception as e:
        raise PasskeyError(f"Bestätigung abgelehnt: {type(e).__name__}") from None
    return v.new_sign_count
