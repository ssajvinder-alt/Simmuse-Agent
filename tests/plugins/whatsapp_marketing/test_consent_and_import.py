"""Consent ledger and CSV import: nobody is messageable without a recorded, sourced opt-in."""

import pytest

from plugins.whatsapp_marketing import contacts, csv_import

from .conftest import make_contact


def test_normalize_phone():
    assert contacts.normalize_phone("+91 98765-43210") == "919876543210"
    assert contacts.normalize_phone("0091 98765 43210") == "919876543210"
    assert contacts.normalize_phone("9876543210", "91") == "919876543210"
    assert contacts.normalize_phone("9876543210", "") == "9876543210"
    assert contacts.normalize_phone("12") is None
    assert contacts.normalize_phone("not a number") is None


def test_opt_in_requires_source():
    with pytest.raises(contacts.ConsentError):
        contacts.record_opt_in("919876543210", source="  ")
    c = contacts.record_opt_in("919876543210", source="in-store QR", evidence="form #12")
    assert c["consent_status"] == "opted_in" and c["consent_source"] == "in-store QR"
    assert contacts.consent_history(c["id"])[0]["evidence"] == "form #12"


def test_csv_without_consent_columns_creates_unmessageable_contacts():
    report = csv_import.import_csv("phone,name\n919876543210,Asha\n919876543211,Ravi\n")
    assert report["created"] == 2 and report["opted_in"] == 0 and report["no_consent"] == 2
    assert {c["consent_status"] for c in contacts.list_contacts()["items"]} == {"none"}


def test_csv_opt_in_needs_a_source_or_operator_attestation():
    text = "phone,name,opt_in\n919876543210,Asha,yes\n"
    assert csv_import.import_csv(text)["opted_in"] == 0  # no source: not consent
    assert csv_import.import_csv(text, consent_source="shop form")["opted_in"] == 0  # source but no attestation
    report = csv_import.import_csv(text, consent_source="shop form", attest_consent=True)
    assert report["opted_in"] == 1
    assert contacts.get_contact_by_phone("919876543210")["consent_source"] == "shop form"


def test_csv_row_level_source_and_date_and_invalid_rows():
    text = ("phone,name,opt_in,consent_source,consent_date,city\n"
            "919876543210,Asha,yes,webinar,2026-01-05,Delhi\n"
            "bad,Nope,yes,webinar,,\n"
            "919876543210,Dup,yes,webinar,,\n"
            "919876543211,Ravi,no,,,Pune\n")
    report = csv_import.import_csv(text)
    assert report["opted_in"] == 1 and report["duplicates"] == 1 and len(report["invalid"]) == 1
    asha = contacts.get_contact_by_phone("919876543210")
    assert asha["attrs"] == {"city": "Delhi"} and asha["consent_at"] < 1.8e9
    assert contacts.get_contact_by_phone("919876543211")["consent_status"] == "none"


def test_import_never_overrides_an_opt_out():
    contacts.record_opt_in("919876543210", "form")
    contacts.record_opt_out("919876543210", "inbound_keyword")
    report = csv_import.import_csv("phone,opt_in,consent_source\n919876543210,yes,form\n")
    assert report["blocked_opted_out"] == 1 and report["opted_in"] == 0
    assert contacts.get_contact_by_phone("919876543210")["consent_status"] == "opted_out"


def test_reconsent_needs_evidence_and_start_keyword_is_the_contacts_own_reversal():
    make_contact()
    contacts.record_opt_out("919876543210", "inbound_keyword")
    with pytest.raises(contacts.ConsentError):
        contacts.record_opt_in("919876543210", "website form")
    with pytest.raises(contacts.ConsentError):
        contacts.record_opt_in("919876543210", "website form", reconsent=True)  # no evidence
    assert contacts.record_opt_in("919876543210", "website form", "new signed form", reconsent=True)["consent_status"] == "opted_in"
    contacts.record_opt_out("919876543210", "inbound_keyword")
    assert contacts.record_opt_in("919876543210", "inbound_keyword", "START")["consent_status"] == "opted_in"


def test_unknown_number_opt_out_is_remembered():
    contacts.record_opt_out("919000000001", "inbound_keyword")
    assert contacts.get_contact_by_phone("919000000001")["consent_status"] == "opted_out"


def test_list_filters_and_lists():
    a = make_contact("919876543210", tags=["vip"])
    make_contact("919876543211", consent=False)
    lst = contacts.create_list("Diwali")
    contacts.add_to_list(lst["id"], [a["id"]])
    assert contacts.list_contacts(tag="vip")["total"] == 1
    assert contacts.list_contacts(consent="none")["total"] == 1
    assert contacts.list_contacts(list_id=lst["id"])["total"] == 1
    assert contacts.get_lists()[0]["opted_in"] == 1
    assert contacts.summary() == {"none": 1, "opted_in": 1, "opted_out": 0, "total": 2}
