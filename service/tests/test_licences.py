from scripts.check_licences import problems


def test_a_licence_that_is_not_allowed_is_named():
    packages = [("good", "MIT"), ("bad", "AGPL-3.0"), ("nobody-knows", "UNKNOWN"), ("either", "GPL-3.0 OR MIT")]
    assert problems(packages, {}) == ["bad: AGPL-3.0", "nobody-knows: UNKNOWN"]


def test_every_part_of_a_joined_licence_must_be_allowed():
    assert problems([("a", "MIT AND LGPL-3.0-or-later"), ("b", "BSD License; MIT License")], {}) == [
        "a: MIT AND LGPL-3.0-or-later"
    ]


def test_an_exception_holds_only_for_its_package_and_licence():
    allowed = {"axe-core": "MPL-2.0"}
    assert problems([("axe-core", "MPL-2.0"), ("other", "MPL-2.0"), ("axe-core", "AGPL-3.0")], allowed) == [
        "other: MPL-2.0",
        "axe-core: AGPL-3.0",
    ]
