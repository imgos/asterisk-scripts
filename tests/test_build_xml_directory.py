import json
import stat
from unittest import mock
from xml.etree import ElementTree

import pytest

import build_xml_directory

BASE_URL = "http://phones.example/"

SINGLE_PAGE_XML = """\
<?xml version="1.0" ?>
<CiscoIPPhoneDirectory>
  <DirectoryEntry>
    <Name>Ada Example</Name>
    <Telephone>92125550100</Telephone>
  </DirectoryEntry>
  <SoftKeyItem>
    <Name>Dial</Name>
    <URL>SoftKey:Dial</URL>
    <Position>1</Position>
  </SoftKeyItem>
  <SoftKeyItem>
    <Name>EditDial</Name>
    <URL>SoftKey:EditDial</URL>
    <Position>2</Position>
  </SoftKeyItem>
  <SoftKeyItem>
    <Name>Exit</Name>
    <URL>SoftKey:Exit</URL>
    <Position>3</Position>
  </SoftKeyItem>
</CiscoIPPhoneDirectory>
"""


@pytest.fixture
def output_dir(tmp_path, monkeypatch):
    # build_cisco_phonebook changes directory; monkeypatch restores it afterwards
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / "www"
    directory.mkdir()
    return directory


@pytest.fixture
def user_config(output_dir):
    return {
        "country_code": "1",
        "dialout_prefix": "9",
        "cisco_directory": {
            "output_directory": f"{output_dir}/",
            "base_url": BASE_URL,
            "filename_base": "list",
            "filename_extension": ".xml",
            "max_entries_per_page": "2",
        },
    }


def file_names(directory):
    return sorted(path.name for path in directory.iterdir())


def entry_names(path):
    return [e.text for e in ElementTree.parse(path).findall("DirectoryEntry/Name")]


def navigation_keys(path):
    return [
        (item.findtext("Name"), item.findtext("URL"), item.findtext("Position"))
        for item in ElementTree.parse(path).findall("SoftKeyItem")
        if item.findtext("Name") in ("Prev", "Next")
    ]


# contacts_to_pages


@pytest.mark.parametrize(
    "country_code, dialout_prefix, expected",
    [
        ("1", "9", "Ada:::92125550100"),
        ("1", "", "Ada:::2125550100"),
        ("", "9", "Ada:::912125550100"),
        ("", "", "Ada:::12125550100"),
    ],
)
def test_number_is_rewritten_for_dialing(
    make_contact, country_code, dialout_prefix, expected
):
    config = {"country_code": country_code, "dialout_prefix": dialout_prefix}
    response = {"connections": [make_contact("Ada", "+12125550100")]}

    phonebook = build_xml_directory.contacts_to_pages(config, response)

    assert phonebook == [expected]


@pytest.mark.parametrize(
    "number",
    [
        pytest.param("+442079460000", id="not-us-12-digits"),
        pytest.param("+33123456789", id="not-us-11-digits"),
        pytest.param("+1212555010", id="too-short"),
        pytest.param("", id="empty"),
    ],
)
def test_unsupported_number_is_skipped(user_config, make_contact, number):
    response = {"connections": [make_contact("Ada", number)]}

    phonebook = build_xml_directory.contacts_to_pages(user_config, response)

    assert phonebook == []


@pytest.mark.parametrize(
    "contact",
    [
        pytest.param({"names": [{"displayName": "Ada"}]}, id="no-phone-numbers"),
        pytest.param(
            {"names": [{"displayName": "Ada"}], "phoneNumbers": [{"value": "555"}]},
            id="no-canonical-form",
        ),
    ],
)
def test_contact_without_usable_number_is_skipped(user_config, contact):
    phonebook = build_xml_directory.contacts_to_pages(
        user_config, {"connections": [contact]}
    )

    assert phonebook == []


def test_each_number_gets_an_entry_in_contact_order(user_config, make_contact):
    response = {
        "connections": [
            make_contact("Bob", "+12125550101", "+12125550102"),
            make_contact("Ada", "+12125550103"),
        ]
    }

    phonebook = build_xml_directory.contacts_to_pages(user_config, response)

    assert phonebook == [
        "Bob:::92125550101",
        "Bob:::92125550102",
        "Ada:::92125550103",
    ]


def test_name_is_transliterated_to_ascii(user_config, make_contact):
    response = {"connections": [make_contact("Zoë Exämple", "+12125550100")]}

    phonebook = build_xml_directory.contacts_to_pages(user_config, response)

    assert phonebook == ["Zoe Example:::92125550100"]


def test_empty_names_list_becomes_unknown(user_config):
    contact = {"names": [], "phoneNumbers": [{"canonicalForm": "+12125550100"}]}

    phonebook = build_xml_directory.contacts_to_pages(
        user_config, {"connections": [contact]}
    )

    assert phonebook == ["Unknown:::92125550100"]


@pytest.mark.xfail(
    strict=True, raises=KeyError, reason="bug: crashes if a contact has no names key"
)
def test_missing_names_key_becomes_unknown(user_config):
    contact = {"phoneNumbers": [{"canonicalForm": "+12125550100"}]}

    phonebook = build_xml_directory.contacts_to_pages(
        user_config, {"connections": [contact]}
    )

    assert phonebook == ["Unknown:::92125550100"]


# build_cisco_phonebook


def test_single_page_file_content(user_config, output_dir):
    build_xml_directory.build_cisco_phonebook(
        user_config, ["Ada Example:::92125550100"]
    )

    assert file_names(output_dir) == ["list0.xml"]
    page = output_dir / "list0.xml"
    assert page.read_text() == SINGLE_PAGE_XML
    assert stat.S_IMODE(page.stat().st_mode) == 0o644


def test_entries_are_split_across_linked_pages(user_config, output_dir):
    phonebook = ["A:::1", "B:::2", "C:::3", "D:::4", "E:::5"]

    build_xml_directory.build_cisco_phonebook(user_config, phonebook)

    assert file_names(output_dir) == ["list0.xml", "list1.xml", "list2.xml"]
    first, middle, last = (output_dir / f"list{i}.xml" for i in range(3))
    assert entry_names(first) == ["A", "B"]
    assert entry_names(middle) == ["C", "D"]
    assert entry_names(last) == ["E"]
    assert navigation_keys(first) == [("Next", f"{BASE_URL}list1.xml", "5")]
    assert navigation_keys(middle) == [
        ("Prev", f"{BASE_URL}list0.xml", "4"),
        ("Next", f"{BASE_URL}list2.xml", "5"),
    ]
    assert navigation_keys(last) == [("Prev", f"{BASE_URL}list1.xml", "4")]


def test_exactly_full_page_does_not_create_an_empty_one(user_config, output_dir):
    build_xml_directory.build_cisco_phonebook(user_config, ["A:::1", "B:::2"])

    assert file_names(output_dir) == ["list0.xml"]


def test_stale_pages_are_removed_and_other_files_kept(user_config, output_dir):
    (output_dir / "list7.xml").write_text("stale")
    (output_dir / "directory.xml").write_text("keep")

    build_xml_directory.build_cisco_phonebook(user_config, ["A:::1"])

    assert file_names(output_dir) == ["directory.xml", "list0.xml"]


def test_empty_phonebook_leaves_existing_pages(user_config, output_dir):
    (output_dir / "list0.xml").write_text("existing")

    build_xml_directory.build_cisco_phonebook(user_config, [])

    assert file_names(output_dir) == ["list0.xml"]
    assert (output_dir / "list0.xml").read_text() == "existing"


def test_special_characters_survive_xml_round_trip(user_config, output_dir):
    build_xml_directory.build_cisco_phonebook(user_config, ["A & B <Co>:::1"])

    assert entry_names(output_dir / "list0.xml") == ["A & B <Co>"]


@pytest.mark.xfail(
    strict=True, raises=ValueError, reason="bug: ':::' in a name breaks the separator"
)
def test_name_containing_separator_is_written(user_config, output_dir):
    build_xml_directory.build_cisco_phonebook(user_config, ["A:::B:::1"])

    assert entry_names(output_dir / "list0.xml") == ["A:::B"]


@pytest.mark.xfail(
    strict=True,
    reason="bug: output_directory without a trailing slash writes to its parent",
)
def test_output_directory_without_trailing_slash(user_config, output_dir):
    user_config["cisco_directory"]["output_directory"] = str(output_dir)

    build_xml_directory.build_cisco_phonebook(user_config, ["A:::1"])

    assert file_names(output_dir) == ["list0.xml"]


# main


def test_main_writes_directory_from_contacts(
    monkeypatch, tmp_path, user_config, output_dir, make_contact, fake_people_api
):
    config_file = tmp_path / "user_config.json"
    config_file.write_text(json.dumps(user_config))
    monkeypatch.setattr(build_xml_directory, "USER_CONFIG_FILE", str(config_file))
    monkeypatch.setattr(build_xml_directory, "get_credentials", mock.Mock())
    fake_people_api({"connections": [make_contact("Ada Example", "+12125550100")]})

    build_xml_directory.main()

    assert file_names(output_dir) == ["list0.xml"]
    assert (output_dir / "list0.xml").read_text() == SINGLE_PAGE_XML
