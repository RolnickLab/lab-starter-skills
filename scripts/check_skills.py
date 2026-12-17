"""Check skill frontmatter, reference files and assets/ or scripts/ files under skills/."""

import re
import sys
from pathlib import Path

import yaml

SKILLS_DIR = Path("skills")
NAME_RE = re.compile(r"^[a-z0-9-]{1,64}$")
MAX_DESCRIPTION_LEN = 1024
# Only bare or references/-prefixed names count; paths like docs/.../PLAN.md are examples.
REFERENCE_RE = re.compile(r"`(?:references/)?([a-z0-9_-]+\.md)`")
# A skill's own files: an assets/ or scripts/ path ending in a file extension, also inside
# commands (`python scripts/x.py`). Paths under another directory (`docs/scripts/x.py`,
# `<skill>/scripts/x.py`) and bare directories (`scripts/`) describe other projects.
LOCAL_FILE_RE = re.compile(r"(?<![\w./-])((?:assets|scripts)/[\w./-]*\.\w+)")
# The lab templates' importer (rewrite_skill_references in import_lab_skills.py) renames skills
# <prefix>-<name> in every text file. A plain word like "planning" is too common to rewrite, so
# a single-word skill name is only found as exactly `name`, /name, or a name/SKILL.md or
# name/references/ path. This flags "<name> skill" written otherwise: with emphasis, a line
# break before "skill", or backticks around the whole phrase. Lowercase only, so prose such as
# "ML skills" passes.
PLAIN_SKILL_MENTION = r"(?<![/\w-])[*_]*({names})[*_]*\s+skills?\b"


def check_plain_skill_mentions(skill_dir: Path, single_word_names: list[str]) -> list[str]:
    """Return "<name> skill" mentions of single-word skills written as a plain word."""
    if not single_word_names:
        return []
    escaped_names = [re.escape(name) for name in single_word_names]
    pattern = re.compile(PLAIN_SKILL_MENTION.format(names="|".join(escaped_names)))
    problems: list[str] = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Binary assets hold no references, and the importer skips them too.
            continue
        for match in pattern.finditer(text):
            line_number = text.count("\n", 0, match.start()) + 1
            name = match.group(1)
            problems.append(
                f"{path}:{line_number}: write `{name}` or /{name}, "
                "not a plain word, so the template importer can prefix it"
            )
    return problems


def check_local_files(skill_dir: Path) -> list[str]:
    """Return assets/ and scripts/ files mentioned in SKILL.md or references/ but missing.

    Unmentioned files are not reported: helper modules, fonts and licenses are legitimately
    reached only through another file or a directory.
    """
    docs = [skill_dir / "SKILL.md", *sorted((skill_dir / "references").glob("*.md"))]
    mentioned: set[str] = set()
    for doc in docs:
        text = doc.read_text(encoding="utf-8")
        mentioned.update(LOCAL_FILE_RE.findall(text))

    missing = sorted(name for name in mentioned if not (skill_dir / name).is_file())
    problems = [f"{skill_dir}: mentions missing {name}" for name in missing]
    return problems


def check_skill(skill_dir: Path, single_word_names: list[str]) -> list[str]:
    """Return the problems found in one skill directory."""
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        return [f"{skill_dir}: missing SKILL.md"]
    text = skill_file.read_text(encoding="utf-8")

    parts = text.split("---\n", maxsplit=2)
    if len(parts) < 3 or parts[0]:
        return [f"{skill_file}: missing frontmatter block"]
    try:
        meta = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        # A colon followed by a space in an unquoted value is the usual cause.
        return [f"{skill_file}: frontmatter is not valid YAML: {exc}"]
    if not isinstance(meta, dict):
        return [f"{skill_file}: frontmatter is not a mapping"]

    problems: list[str] = []
    name = meta.get("name")
    if name != skill_dir.name or not NAME_RE.match(skill_dir.name):
        problems.append(
            f"{skill_file}: name {name!r} must equal the directory name and match {NAME_RE.pattern}"
        )
    description = meta.get("description")
    if not isinstance(description, str) or not description.strip():
        problems.append(f"{skill_file}: description is missing or empty")
    elif len(description) > MAX_DESCRIPTION_LEN:
        problems.append(
            f"{skill_file}: description is {len(description)} chars, max {MAX_DESCRIPTION_LEN}"
        )

    mentioned = set(REFERENCE_RE.findall(text))
    present = {p.name for p in (skill_dir / "references").glob("*.md")}
    problems += [
        f"{skill_file}: mentions missing references/{n}"
        for n in sorted(mentioned - present)
    ]
    problems += [
        f"{skill_dir / 'references' / n}: not mentioned in SKILL.md"
        for n in sorted(present - mentioned)
    ]
    problems += check_local_files(skill_dir=skill_dir)
    problems += check_plain_skill_mentions(
        skill_dir=skill_dir, single_word_names=single_word_names
    )
    return problems


def main() -> int:
    skill_dirs = [d for d in sorted(SKILLS_DIR.iterdir()) if d.is_dir()]
    single_word_names = [d.name for d in skill_dirs if "-" not in d.name]
    problems = [
        p
        for d in skill_dirs
        for p in check_skill(skill_dir=d, single_word_names=single_word_names)
    ]
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
