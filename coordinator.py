"""Login + Scraping-Client und DataUpdateCoordinator für BVS eOPAC."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from typing import Any

import requests
from bs4 import BeautifulSoup

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    BASE_URL,
    DEFAULT_SCAN_INTERVAL,
    GERMAN_MONTHS,
    RESERVATION_STATUS_MAP,
    STATUS_MAP,
)

_LOGGER = logging.getLogger(__name__)

# Pfad bzw. Element-ID, die in Anubis-Seiten vorkommen
ANUBIS_MARKERS = ("/.within.website/", "anubis_challenge")

DATE_RE = re.compile(r"(\d{1,2})\.\s*([A-Za-zÄäÖöÜü]+)\.?", re.UNICODE)


class EopacAuthError(Exception):
    """Login fehlgeschlagen (falsche Zugangsdaten)."""


class EopacConnectionError(Exception):
    """Bücherei-Portal nicht erreichbar / unerwartete Antwort."""


def _check_bot_protection(resp: requests.Response) -> None:
    """Meldet eine Bot-Schutz-Seite (Anubis) als eigenen, verständlichen Fehler.

    Der Schutz wird bewusst nicht umgangen.
    """
    if any(marker in resp.text for marker in ANUBIS_MARKERS):
        raise EopacConnectionError(
            "Bot-Schutz (Anubis) blockiert den Abruf - "
            "Freischaltung beim Betreiber anfragen"
        )


def _parse_german_partial_date(text: str, today: date) -> str | None:
    """Wandelt Texte wie 'So., 23. Aug.' in ein ISO-Datum um.

    Das Portal zeigt kein Jahr an. Liegt der berechnete Tag mehr als
    ~2 Monate in der Vergangenheit, gehen wir von einem Jahreswechsel aus.
    """
    match = DATE_RE.search(text)
    if not match:
        return None
    day = int(match.group(1))
    month_raw = match.group(2).lower()[:3]
    month = GERMAN_MONTHS.get(month_raw)
    if not month:
        return None
    year = today.year
    try:
        candidate = date(year, month, day)
    except ValueError:
        return None
    if (today - candidate).days > 60:
        candidate = date(year + 1, month, day)
    return candidate.isoformat()


def _first_class(classes: list[str], mapping: dict[str, str]) -> tuple[str | None, str | None]:
    """Gibt (raw_class, gemappter_status) für die erste bekannte Status-Klasse zurück."""
    for cls in classes:
        if cls in mapping:
            return cls, mapping[cls]
    return None, None


class EopacClient:
    """Synchroner Client (läuft im Executor-Thread von HA)."""

    def __init__(self, library: str, username: str, password: str) -> None:
        self._library = library
        self._username = username
        self._password = password
        self._session = requests.Session()
        self._session.headers.update(
            {"User-Agent": "Mozilla/5.0 (Home Assistant eopac_buecherei integration)"}
        )
        self._reader_url = f"{BASE_URL}/{library}/reader/"

    def _login(self) -> BeautifulSoup:
        resp = self._session.get(self._reader_url, timeout=20)
        _check_bot_protection(resp)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
        if csrf_input is None or not csrf_input.get("value"):
            raise EopacConnectionError("CSRF-Token nicht gefunden - Seitenstruktur geändert?")
        csrf_token = csrf_input["value"]

        payload = {
            "csrfmiddlewaretoken": csrf_token,
            "action": "login",
            "username": self._username,
            "password": self._password,
        }
        headers = {"Referer": self._reader_url}
        resp = self._session.post(
            self._reader_url, data=payload, headers=headers, timeout=20
        )
        _check_bot_protection(resp)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        if "Login zum Leserkonto" in resp.text or soup.find(
            "input", {"name": "username"}
        ):
            raise EopacAuthError("Login fehlgeschlagen - Lesernummer/Passwort prüfen")

        return soup

    @staticmethod
    def _parse_items(soup: BeautifulSoup, list_class: str, status_map: dict[str, str], today: date) -> list[dict[str, Any]]:
        container = soup.find("div", class_=list_class)
        if container is None:
            return []
        items: list[dict[str, Any]] = []
        for item_div in container.find_all("div", class_="item", recursive=False):
            classes = item_div.get("class", [])
            raw_status, status = _first_class(classes, status_map)

            title_el = item_div.select_one("span.item-fulltitle")
            author_el = item_div.select_one("div.item-author")
            info_el = item_div.select_one("div.item-account-status")

            title = title_el.get_text(strip=True) if title_el else None
            author = author_el.get_text(strip=True) if author_el else None
            info_text = info_el.get_text(strip=True) if info_el else None

            due_date = _parse_german_partial_date(info_text, today) if info_text else None
            days_remaining = None
            if due_date:
                days_remaining = (date.fromisoformat(due_date) - today).days

            items.append(
                {
                    "title": title,
                    "author": author,
                    "status": status,
                    "status_raw": raw_status,
                    "info_text": info_text,
                    "due_date": due_date,
                    "days_remaining": days_remaining,
                    "is_new": item_div.select_one("span.item-title-new") is not None,
                }
            )
        return items

    @staticmethod
    def _parse_overview(soup: BeautifulSoup) -> dict[str, Any]:
        overview: dict[str, Any] = {}
        for el in soup.select("div.reader-overview-element"):
            link = el.select_one("a.reader-overview-element-link")
            count_el = el.select_one("strong.reader-overview-element-count")
            if not link or not count_el:
                continue
            label = link.get_text(strip=True).replace(
                count_el.get_text(strip=True), ""
            ).strip()
            if not label:
                # bei "ausgeliehen" / "vorgemerkt" steht der Zähler VOR dem Label
                label = link.get_text(strip=True)
            overview[label.lower()] = count_el.get_text(strip=True)
        return overview

    def fetch(self) -> dict[str, Any]:
        today = date.today()
        try:
            soup = self._login()
        except (EopacAuthError, EopacConnectionError):
            raise
        except requests.RequestException as err:
            raise EopacConnectionError(str(err)) from err

        lendings = self._parse_items(
            soup, "reader-listing-lendings", STATUS_MAP, today
        )
        reservations = self._parse_items(
            soup, "reader-listing-reservations", RESERVATION_STATUS_MAP, today
        )
        overview = self._parse_overview(soup)

        due_dates = [i["due_date"] for i in lendings if i["due_date"]]
        next_due = min(due_dates) if due_dates else None
        overdue_count = sum(
            1 for i in lendings if i["status"] in ("faellig", "faellig_vorgemerkt")
        )

        return {
            "lendings": lendings,
            "reservations": reservations,
            "overview": overview,
            "next_due_date": next_due,
            "overdue_count": overdue_count,
            "last_update": datetime.now().isoformat(),
        }

    def close(self) -> None:
        self._session.close()


class EopacDataUpdateCoordinator(DataUpdateCoordinator):
    """Koordiniert das periodische Abrufen der Leserkonto-Daten."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: EopacClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"eopac_buecherei_{entry.entry_id}",
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = client
        self.entry = entry

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.hass.async_add_executor_job(self.client.fetch)
        except EopacAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EopacConnectionError as err:
            raise UpdateFailed(str(err)) from err
