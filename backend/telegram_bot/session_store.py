"""Persist Telegram chat links locally and synchronize them through the API client."""

import asyncio
import json
import os
from typing import Optional

from . import config
from .api_client import ApiClient, ApiNotFoundError


class SessionStoreError(RuntimeError):
    """Raised when the local session map cannot be read or written."""


_LOCK = asyncio.Lock()


def _read_links() -> dict:
    try:
        with open(config.SESSION_STORE_PATH, "r", encoding="utf-8") as session_file:
            data = json.load(session_file)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as error:
        raise SessionStoreError("Unable to read the Telegram session store.") from error

    if not isinstance(data, dict):
        raise SessionStoreError("The Telegram session store must contain a JSON object.")

    links = {}
    for chat_id, patient_id in data.items():
        if isinstance(chat_id, str) and type(patient_id) is int and patient_id > 0:
            links[chat_id] = patient_id
    return links


def _write_links(links: dict) -> None:
    path = config.SESSION_STORE_PATH
    parent = os.path.dirname(os.path.abspath(path))
    temporary_path = f"{path}.tmp"
    try:
        os.makedirs(parent, exist_ok=True)
        with open(temporary_path, "w", encoding="utf-8") as session_file:
            json.dump(links, session_file, indent=2, sort_keys=True)
            session_file.write("\n")
        os.replace(temporary_path, path)
    except OSError as error:
        try:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)
        except OSError:
            pass
        raise SessionStoreError("Unable to save the Telegram session store.") from error


async def link_chat(chat_id: str, patient_id: int, client: ApiClient) -> None:
    """Sync a link with the backend, then atomically persist the local copy."""
    async with _LOCK:
        await client.sync_chat_link(chat_id, patient_id)
        links = await asyncio.to_thread(_read_links)
        links[str(chat_id)] = int(patient_id)
        await asyncio.to_thread(_write_links, links)


async def get_linked_patient_id(chat_id: str, client: ApiClient) -> Optional[int]:
    """Read the local link, recovering and caching it from the backend if needed."""
    async with _LOCK:
        links = await asyncio.to_thread(_read_links)
        patient_id = links.get(str(chat_id))
        if patient_id is not None:
            try:
                await client.get_patient(patient_id)
            except ApiNotFoundError:
                links.pop(str(chat_id), None)
                await asyncio.to_thread(_write_links, links)
                return None
            return patient_id

        try:
            remote_link = await client.get_chat_link(str(chat_id))
        except ApiNotFoundError:
            return None

        patient_id = int(remote_link["patient_id"])
        try:
            await client.get_patient(patient_id)
        except ApiNotFoundError:
            return None
        links[str(chat_id)] = patient_id
        await asyncio.to_thread(_write_links, links)
        return patient_id
