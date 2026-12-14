"""Validate the frontmatter, section order, and token references of a DESIGN.md."""

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("This validator requires PyYAML.")


TOKEN_GROUPS = ("colors", "typography", "rounded", "spacing", "components")
SECTIONS = (
    "Overview",
    "Colors",
    "Typography",
    "Layout",
    "Elevation & Depth",
    "Shapes",
    "Components",
    "Do's and Don'ts",
    "Responsive Behavior",
    "Iteration Guide",
    "Known Gaps",
)
TOKEN_REFERENCE = re.compile(
    r"\{((?:" + "|".join(TOKEN_GROUPS) + r")(?:\.[a-zA-Z0-9_-]+)+)\}"
)


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise yaml.YAMLError(f"Duplicate YAML key at {node.start_mark}")
        return mapping


def validate(document):
    match = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*\n(.*)\Z", document, re.S)
    if not match:
        return ["Expected YAML frontmatter enclosed by --- lines."]

    frontmatter, body = match.groups()
    try:
        tokens = yaml.load(frontmatter, Loader=UniqueKeyLoader)
    except yaml.YAMLError as error:
        return [str(error)]
    if not isinstance(tokens, dict):
        return ["Frontmatter must be a YAML mapping."]

    errors = []
    if tokens.get("version") != "alpha":
        errors.append("Expected version: alpha.")
    for key in ("name", "description"):
        if not isinstance(tokens.get(key), str) or not tokens[key].strip():
            errors.append(f"{key} must be a non-empty string.")
    for group in TOKEN_GROUPS:
        if not isinstance(tokens.get(group), dict):
            errors.append(f"{group} must be a YAML mapping.")

    headings = [
        heading.strip() for heading in re.findall(r"^## ([^\n]+)", body, re.M)
        if heading.strip() in SECTIONS
    ]
    if headings != list(SECTIONS):
        errors.append(f"Expected these sections once each and in order: {', '.join(SECTIONS)}.")
    for reference in sorted(set(TOKEN_REFERENCE.findall(document))):
        value = tokens
        for part in reference.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value is None:
            errors.append(f"Unresolved token reference: {{{reference}}}.")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    path = parser.parse_args().design
    try:
        errors = validate(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError) as error:
        sys.exit(str(error))
    if errors:
        sys.exit("\n".join(errors))
    print(f"{path}: frontmatter, sections, and references are valid.")


if __name__ == "__main__":
    main()
