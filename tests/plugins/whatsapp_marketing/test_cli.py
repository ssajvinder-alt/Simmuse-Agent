"""CLI wiring: import with consent attestation, opt-out, and tick through the real argparse tree."""

import argparse
import json

from plugins.whatsapp_marketing import cli, contacts

from .conftest import approved_template, make_contact


def _run(argv, capsys):
    parser = argparse.ArgumentParser()
    cli.register_cli(parser)
    cli.wm_command(parser.parse_args(argv))
    return capsys.readouterr().out


def test_import_requires_the_attestation_flag_to_record_consent(tmp_path, capsys):
    csv_file = tmp_path / "c.csv"
    csv_file.write_text("phone,name,opt_in\n919876543210,Asha,yes\n", encoding="utf-8")

    plain = json.loads(_run(["import", str(csv_file), "--consent-source", "form"], capsys))
    assert plain["opted_in"] == 0 and contacts.get_contact_by_phone("919876543210")["consent_status"] == "none"

    attested = json.loads(_run(["import", str(csv_file), "--consent-source", "form", "--attest-consent"], capsys))
    assert attested["opted_in"] == 1


def test_opt_out_and_campaign_listing(capsys):
    make_contact()
    _run(["opt-out", "919876543210"], capsys)
    assert contacts.get_contact_by_phone("919876543210")["consent_status"] == "opted_out"
    approved_template()
    assert json.loads(_run(["campaign", "list"], capsys)) == []


def test_no_subcommand_prints_usage(capsys):
    assert "usage: whatsapp-marketing" in _run([], capsys)
