"""Decide if the owner approved an issue for work without the owner. Without full data the answer is no.

Rules: docs/specs/approved-issues.md, "Approval". GitHub shows an action of an
agent with the owner's login as an action of the owner. So a change of the text after
the approval cancels it, and the guard keeps agents from adding the label.
"""

import json
import subprocess

OWNER = "adityaduggal"
REPO = "ai-coding"
LABEL = "approved"
EPIC = "type:epic"
TIMEOUT = 60
QUERY = """
query($owner: String!, $repo: String!, $label: String!) {
  repository(owner: $owner, name: $repo) {
    issues(first: 50, states: OPEN, labels: [$label], orderBy: {field: CREATED_AT, direction: ASC}) {
      nodes {
        number title state body
        author { login }
        labels(first: 100) { nodes { name } }
        userContentEdits(first: 100) { totalCount nodes { editor { login } editedAt } }
      }
    }
  }
}"""


def candidates():
    """The open issues with the label, lowest number first."""
    fields = ["-f", "query=" + QUERY, "-f", "owner=" + OWNER, "-f", "repo=" + REPO, "-f", "label=" + LABEL]
    answer = json.loads(gh("api", "graphql", *fields))
    return sorted(answer["data"]["repository"]["issues"]["nodes"], key=lambda issue: issue["number"])


def events(number):
    """The events of an issue, oldest first."""
    path = "repos/%s/%s/issues/%d/events?per_page=100" % (OWNER, REPO, number)
    pages = json.loads(gh("api", "--paginate", "--slurp", path))
    return [event for page in pages for event in page]


def gh(*args):
    return subprocess.run(
        ["gh", *args], capture_output=True, text=True, check=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL
    ).stdout


def autonomous():
    """The flag on GitHub: the local ai-coding.json may be the one of a branch."""
    path = "repos/%s/%s/contents/ai-coding.json?ref=master" % (OWNER, REPO)
    policy = json.loads(gh("api", "-H", "Accept: application/vnd.github.raw+json", path))
    return policy.get("autonomous") is True


def refusal(issue, history):
    """Why nobody may work on this issue without the owner, or None when the owner approved it."""
    try:
        return find_refusal(issue, history)
    except (KeyError, TypeError, AttributeError) as error:
        return "GitHub data is missing (%s: %s)" % (type(error).__name__, error)


def find_refusal(issue, history):
    if issue["state"] != "OPEN":
        return "it is not open"
    if LABEL not in label_names(issue):
        return "it does not have the label %s" % LABEL
    if login(issue["author"]) != OWNER:
        return "%s wrote it, not %s" % (login(issue["author"]), OWNER)
    return refused_label(history) or refused_text(issue["userContentEdits"], history)


def label_names(issue):
    return [label["name"] for label in issue["labels"]["nodes"]]


def refused_label(history):
    last = last_label_event(history)
    if last is None:
        return "GitHub has no event for the label %s" % LABEL
    if last["event"] != "labeled":
        return "the label %s was removed" % LABEL
    if login(last["actor"]) != OWNER:
        return "%s added the label %s, not %s" % (login(last["actor"]), LABEL, OWNER)
    if last["performed_via_github_app"] is not None:
        return "an app added the label %s" % LABEL
    return None


def refused_text(edits, history):
    approved = approved_at(history)
    if edits["totalCount"] != len(edits["nodes"]):
        return "some edits of the text are missing in the answer of GitHub"
    for edit in edits["nodes"]:
        if login(edit["editor"]) != OWNER:
            return "%s edited the text" % login(edit["editor"])
    changes = [edit["editedAt"] for edit in edits["nodes"]]
    changes += [event["created_at"] for event in history if event["event"] == "renamed"]
    # Times are ISO 8601 in UTC, so text order is time order.
    if any(at >= approved for at in changes):
        return (
            "the text or the title changed after the approval. The owner removes the label and adds it again"
        )
    return None


def approved_at(history):
    return last_label_event(history)["created_at"]


def last_label_event(history):
    found = [
        event
        for event in history
        if event["event"] in ("labeled", "unlabeled") and event["label"]["name"] == LABEL
    ]
    return found[-1] if found else None


def login(user):
    """GitHub gives null for a deleted account."""
    return user["login"] if user else "a deleted account"
