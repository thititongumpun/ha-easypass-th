"""What Home Assistant does when Easy Pass refuses a login. Needs pytest-homeassistant."""
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant")

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.easypass_th.const import DOMAIN
from custom_components.easypass_th.models import EasyPassCard
from custom_components.easypass_th.scraper import (
    EasyPassAuthError,
    EasyPassConnectionError,
    EasyPassSocialLoginError,
)

SCRAPER = "custom_components.easypass_th.scraper.EasyPassScraper"
CARD = EasyPassCard(serial_number="S1", license_plate="1กก 1111", balance=100.0)


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="user", data={"username": "user", "password": "old"}
    )
    entry.add_to_hass(hass)
    return entry


async def test_wrong_password_at_startup_asks_for_a_new_one(hass, entry):
    with patch(f"{SCRAPER}.fetch_cards", side_effect=EasyPassAuthError("no")) as fetch:
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR  # not SETUP_RETRY: no login loop
    assert fetch.call_count == 1  # opening the form must not log in with the old password
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH
    assert flow["step_id"] == "reauth_confirm"

    with patch(f"{SCRAPER}.fetch_cards", return_value=[CARD]):
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"password": "new"}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {"username": "user", "password": "new"}
    assert entry.state is ConfigEntryState.LOADED


@pytest.mark.parametrize(
    "error", [EasyPassConnectionError("down"), EasyPassSocialLoginError("html")]
)
async def test_portal_down_at_startup_retries(hass, entry, error):
    with patch(f"{SCRAPER}.fetch_cards", side_effect=error):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress()


async def test_social_login_account_gets_its_own_message(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    with patch(f"{SCRAPER}._do_login", side_effect=EasyPassSocialLoginError("html")) as login:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "user", "password": "x"}
        )

    assert result["errors"] == {"base": "social_login"}
    assert login.call_count == 1
