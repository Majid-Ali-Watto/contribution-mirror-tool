"""What a mirror commit says besides its date (MIRROR_COPY / --copy). By default nothing: every mirror commit has the
same message. The user can choose to copy more from their own commits: the message (or only its first line), the hash
and the project's name. Pull requests, reviews and issues are always dates only.

A copied message must not do anything on the mirror's host: pushed text such as `Fixes acme/app#12` closes that issue,
`@name` notifies a person, and a `Co-authored-by:` line credits a colleague. See `harmless`."""
import re
from collections import Counter

from .gitutil import commit_messages
from .logsetup import redact
from .report import short_name
from .settings import MIRRORED_BY, MSG

PARTS = {"subject": "first line of the message", "message": "whole message", "hash": "hash", "repo": "project name"}

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_PERSON_LINE = re.compile(r"^[ \t]*[\w-]+:.*<[^<>\s]+@[^<>\s]+>[ \t]*$\n?", re.M)     # Co-authored-by:, Signed-off-by:, ...
_REFERENCE = re.compile(r"([@#](?=\w)|!(?=\d)|:/(?=/))")                             # @name, #12, a/b#12, a/b!12, links
_BREAK = "\u200b"                       # zero-width space: looks the same, but hosts no longer see a reference


def parse_copy(value):
    """The chosen parts, in a fixed order. `timestamp` may be named (it is always copied). Raises ValueError."""
    words = {w for w in re.split(r"[\s,;]+", (value or "").lower()) if w} - {"timestamp"}
    unknown = words - set(PARTS)
    if unknown:
        raise ValueError(f"cannot copy '{sorted(unknown)[0]}': use any of {', '.join(PARTS)} (empty: only the date)")
    if "message" in words:
        words.discard("subject")
    return tuple(p for p in PARTS if p in words)


def harmless(text):
    """`text` without credentials, control characters and lines that credit a person, and with references broken."""
    return _REFERENCE.sub(rf"\1{_BREAK}", _PERSON_LINE.sub("", _CONTROL.sub("", redact(text)))).strip()


class Details:
    """Collects, during a scan, what the messages of the new mirror commits need."""
    def __init__(self, parts, existing):
        self.parts, self.existing = parts, existing
        self.texts, self.commits = {}, {}               # {hash: message}, {date: [(source label, hash)]}

    def read(self, repo, commits, env=None):
        """Read the messages of the commits ({hash: date}) that may be new. Raises RuntimeError like the scan."""
        if "subject" in self.parts or "message" in self.parts:
            count = Counter(commits.values())
            self.texts.update(commit_messages(repo, [s for s, d in commits.items() if count[d] > self.existing[d]], env))

    def add(self, label, sha, date):
        self.commits.setdefault(date, []).append((label, sha))

    def messages(self, todo):
        """{date: [message of each commit to write]}; dates of pull requests, reviews and issues get none."""
        out = {}
        for date, n in todo.items():
            found = sorted(self.commits.get(date, []), key=lambda c: c[1] not in self.texts)[:n]
            if found:
                out[date] = [self._message(label, sha) for label, sha in found]
        return out

    def _message(self, label, sha):
        text = harmless(self.texts.get(sha, ""))
        if "subject" in self.parts:
            text = text.split("\n", 1)[0].strip()
        end = [MIRRORED_BY] + ([f"Source-commit: {sha}"] if "hash" in self.parts else []) + (
            [f"Source-repo: {harmless(short_name(label))}"] if "repo" in self.parts else [])
        return f"{text or MSG}\n\n" + "\n".join(end)
