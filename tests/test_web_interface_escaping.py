"""
Values from outside the app do not reach the page through innerHTML.

Run labels come from bulk import file names and scrape URLs, folder names come off disk
through /api/browse, the external URL is whatever somebody typed into the settings
form, and the signed in username comes from the identity provider. Written into innerHTML they are markup, so a label containing a script tag runs
every time somebody opens the run history or the log modal, long after whoever wrote the
label has gone. Each of those values goes into a child element with textContent instead,
which puts it on the page as text whatever it contains. It is the same reasoning as the
Apprise URL row, which assigns its URL as a property for the same reason.

This reads the shipped script rather than running it: there is no JavaScript test runner
here, and adding one for five call sites would cost more than it is worth. What it cannot
see is which element a value lands in, only that it lands in one by textContent.

The run history label and outcome cells are the exception. They are built with DOM calls
rather than written as markup, and when node is installed the label cell builder runs
under it against a stand-in document that refuses innerHTML.

One sink is still open. updateStatus writes its message with innerHTML, and server status
messages carry file names and run labels into it. So do messages the page raises itself:
showLogsforRun puts the run label into one when a run has no log file or its log cannot be
read, and openBulkImportFile puts the file name into one when the file is missing. Writing
the status bar as text is a separate change.
"""

import json
import os
import re
import shutil
import subprocess

import pytest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "static", "web_interface.js")

# The expressions the fix moved out of innerHTML, each one an outside value.
OUTSIDE_VALUES = [
    "folder.name",       # a directory name on disk, from /api/browse
    "label",             # the run label, on the delete confirmation
    "runLabel",          # the run label, on the log modal title
    "externalURL.value", # whatever has been typed into the external URL field
    "timestamp",         # the run timestamp, formatted onto the delete confirmation
    "data.username",     # the signed in user, from the identity provider or the login form
]


@pytest.fixture(scope="module")
def script():
    with open(SCRIPT, encoding="utf-8") as handle:
        return handle.read()


def _template_literals_assigned_to_inner_html(source):
    """Every template literal assigned straight to innerHTML, without its backticks."""
    templates = []
    for assignment in re.finditer(r"\.innerHTML\s*=\s*`", source):
        start = assignment.end()
        position = start
        depth = 0
        while position < len(source):
            character = source[position]
            if character == "\\":
                position += 2
                continue
            if source.startswith("${", position):
                depth += 1
                position += 2
                continue
            if character == "}" and depth:
                depth -= 1
            elif character == "`" and not depth:
                templates.append(source[start:position])
                break
            position += 1
    return templates


def _interpolations(template):
    """The expressions inside the ${...} of a template literal."""
    return re.findall(r"\$\{([^}]*)\}", template)


# A marker from the static shell of each site the fix touched.
FIXED_SITES = [
    "bi bi-folder",                 # the directory browser
    "You are about to delete run",  # the delete run confirmation
    "bi bi-file-earmark-text",      # the log modal title
    "as an allowed callback URL",   # the OIDC callback alert
    "Signed is as",                 # the signed in banner
]


@pytest.mark.unit
@pytest.mark.parametrize("marker", FIXED_SITES)
def test_the_scanner_reaches_every_site_the_fix_touched(script, marker):
    """A scanner that missed these would pass every test below without reading them."""
    templates = _template_literals_assigned_to_inner_html(script)

    assert any(marker in template for template in templates)


@pytest.mark.unit
def test_every_interpolation_in_every_template_is_read(script):
    """`[^}]*` stops at the first brace, so a nested one would hide what follows it."""
    for template in _template_literals_assigned_to_inner_html(script):
        assert len(_interpolations(template)) == template.count("${")


@pytest.mark.unit
@pytest.mark.parametrize("value", OUTSIDE_VALUES)
def test_no_outside_value_is_interpolated_into_innerhtml(script, value):
    pattern = re.compile(r"\b%s\b" % re.escape(value))
    offenders = [
        interpolation
        for template in _template_literals_assigned_to_inner_html(script)
        for interpolation in _interpolations(template)
        if pattern.search(interpolation)
    ]

    assert offenders == []


@pytest.mark.unit
@pytest.mark.parametrize("value", OUTSIDE_VALUES)
def test_every_outside_value_is_written_with_textcontent(script, value):
    """Moved out of innerHTML, each value still has to reach the page somewhere."""
    pattern = re.compile(r"\.textContent\s*=\s*[^;\n]*\b%s\b" % re.escape(value))

    assert pattern.search(script) is not None


# loadRunHistory and the functions it builds the label and outcome cells with.
RUN_HISTORY_FUNCTIONS = ["loadRunHistory", "runLabelCell", "runDeleteIcon", "runOutcomeCell"]
RUN_HISTORY_CELL_BUILDERS = ["runLabelCell", "runDeleteIcon", "runOutcomeCell"]


def _function_source(source, name):
    """The source of a top level function, from its declaration to its closing brace."""
    declaration = re.search(r"^function %s\(" % re.escape(name), source, re.MULTILINE)
    assert declaration is not None, name
    position = source.index("{", declaration.end())
    depth = 0
    for index in range(position, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if not depth:
                return source[declaration.start():index + 1]
    raise AssertionError(f"{name} never closes")


def _template_literals(source):
    """Every template literal in the source, without its backticks."""
    return re.findall(r"`([^`]*)`", source)


@pytest.fixture(scope="module")
def run_history_source(script):
    return "\n".join(_function_source(script, name) for name in RUN_HISTORY_FUNCTIONS)


@pytest.mark.unit
def test_the_run_history_table_takes_no_server_built_markup(script):
    assert "html_label" not in script


@pytest.mark.unit
@pytest.mark.parametrize("name", RUN_HISTORY_CELL_BUILDERS)
def test_the_run_history_cell_builders_write_no_markup(script, name):
    source = _function_source(script, name)

    assert re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", source) is None


@pytest.mark.unit
def test_the_template_scanner_reaches_the_run_history_table(run_history_source):
    """A scanner that found no templates would pass the check below without reading any."""
    assert any("formatDateTime(run.started_at)" in template
               for template in _template_literals(run_history_source))


@pytest.mark.unit
def test_no_template_literal_in_the_run_history_table_interpolates_the_label(run_history_source):
    """The label went into an inline onclick argument, where an apostrophe ended the string."""
    offenders = [
        interpolation
        for template in _template_literals(run_history_source)
        for interpolation in _interpolations(template)
        if re.search(r"\blabel(_text)?\b", interpolation)
    ]

    assert offenders == []


@pytest.mark.unit
def test_the_run_history_table_attaches_no_inline_handlers(run_history_source):
    assert "onclick" not in run_history_source


@pytest.mark.unit
def test_the_run_history_controls_are_attached_with_addeventlistener(run_history_source):
    assert re.search(r'addEventListener\("click", \(\) => deleteRun\(run\.started_at, run\.label_text\)\)',
                     run_history_source)
    assert re.search(r'addEventListener\("click", \(\) => showLogsforRun\(run\.log_file, run\.label\)\)',
                     run_history_source)
    assert re.search(r"openBulkImportFile\(label\);", run_history_source)


@pytest.mark.unit
def test_a_run_label_is_a_link_only_when_it_starts_with_https(run_history_source):
    """A label that merely contains https, a javascript: one say, never becomes an href."""
    assignments = re.findall(r"\.href\s*=\s*label;", run_history_source)
    guarded = re.findall(r'if \(label\.startsWith\("https://"\)\) \{\s*\w+\.href\s*=\s*label;',
                         run_history_source)

    assert len(assignments) == 1
    assert len(guarded) == 1


@pytest.mark.unit
def test_the_run_label_is_written_as_text(run_history_source):
    assert re.search(r"\.textContent\s*=\s*label;", run_history_source)
    assert re.search(r"\.title\s*=\s*label;", run_history_source)


# A stand-in for the parts of the DOM the label cell builder uses. Setting innerHTML, outerHTML
# or calling insertAdjacentHTML throws, so a builder that wrote markup fails the run. The cell
# comes back as a JSON tree of tags, titles, hrefs and text, along with every call the cell's
# click handlers make.
FAKE_DOCUMENT = """
const calls = [];
const deleteRun = (...args) => calls.push(["deleteRun", ...args]);
const openBulkImportFile = (...args) => calls.push(["openBulkImportFile", ...args]);
const showLogsforRun = (...args) => calls.push(["showLogsforRun", ...args]);

class FakeElement {
    constructor(tag) {
        this.tag = tag;
        this.children = [];
        this.style = {};
        this.listeners = {};
    }
    set innerHTML(value) { throw new Error(`innerHTML set on ${this.tag}`); }
    set outerHTML(value) { throw new Error(`outerHTML set on ${this.tag}`); }
    insertAdjacentHTML() { throw new Error(`insertAdjacentHTML on ${this.tag}`); }
    set textContent(value) { this.children = [String(value)]; }
    append(...nodes) { this.children.push(...nodes); }
    appendChild(node) { this.children.push(node); return node; }
    addEventListener(type, listener) { this.listeners[type] = listener; }
}

const document = {
    createElement: (tag) => new FakeElement(tag),
    createDocumentFragment: () => new FakeElement("#fragment"),
};

function serialise(node) {
    if (typeof node === "string") {
        return { text: node };
    }
    for (const listener of Object.values(node.listeners)) {
        listener({ preventDefault() {} });
    }
    return {
        tag: node.tag,
        title: node.title,
        href: node.href,
        children: node.children.map(serialise),
    };
}
"""

MARKUP = "<img src=x onerror=alert(1)>"

# A run as load_run_history sends it, for each kind of label cell, every one carrying markup.
MARKUP_RUNS = {
    "url": {"label": "https://mediux.pro/sets/" + MARKUP, "label_text": "https://mediux.io/sets/" + MARKUP,
            "label_kind": "url", "url_source": "MediUX", "url_type_icon": "brush",
            "url_type_label": "Set", "url_id": MARKUP},
    "url_error": {"label": "https://" + MARKUP, "label_text": "https://" + MARKUP, "label_kind": "url_error"},
    "kometa": {"label": "kometa_" + MARKUP, "label_text": "Kometa " + MARKUP, "label_kind": "kometa"},
    "bulk_import": {"label": MARKUP + ".txt", "label_text": MARKUP + ".txt", "label_kind": "bulk_import"},
    "text": {"label": MARKUP, "label_text": MARKUP, "label_kind": "text"},
}


def _walk(node):
    yield node
    for child in node.get("children", []):
        yield from _walk(child)


@pytest.fixture(scope="module")
def built_label_cells(script):
    if shutil.which("node") is None:
        pytest.skip("needs node to run the shipped label cell builder")
    program = FAKE_DOCUMENT + _function_source(script, "runDeleteIcon") + _function_source(script, "runLabelCell") + """
const runs = JSON.parse(process.argv[1]);
const cells = {};
for (const [kind, run] of Object.entries(runs)) {
    calls.length = 0;
    run.started_at = "2026-12-21T00:00:00+00:00";
    const cell = serialise(runLabelCell(run));
    cells[kind] = { cell, calls: calls.slice() };
}
process.stdout.write(JSON.stringify(cells));
"""
    result = subprocess.run(["node", "-e", program, json.dumps(MARKUP_RUNS)],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


@pytest.mark.unit
@pytest.mark.parametrize("kind", list(MARKUP_RUNS))
def test_a_markup_label_reaches_the_page_as_text_in_every_kind_of_label_cell(built_label_cells, kind):
    """Each kind of label cell is built under node from a run whose label carries markup. The
    builder never touches innerHTML, makes no element but a link, an icon and a span, and the
    markup arrives whole as text, as a title, or as the value its controls hand on."""
    built = built_label_cells[kind]
    nodes = list(_walk(built["cell"]))

    assert {node["tag"] for node in nodes if "tag" in node} <= {"#fragment", "a", "i", "span"}
    shown = [node["text"] for node in nodes if "text" in node]
    shown += [node["title"] for node in nodes if node.get("title")]
    shown += [str(argument) for call in built["calls"] for argument in call[1:]]
    assert any(MARKUP in value for value in shown)


@pytest.mark.unit
def test_each_kind_of_label_cell_shows_what_load_run_history_sent(built_label_cells):
    def texts(kind):
        return [node["text"] for node in _walk(built_label_cells[kind]["cell"]) if "text" in node]

    def titles(kind):
        return [node["title"] for node in _walk(built_label_cells[kind]["cell"]) if node.get("title")]

    url_cell = built_label_cells["url"]["cell"]
    link = next(node for node in _walk(url_cell) if node.get("tag") == "a")
    assert link["href"] == MARKUP_RUNS["url"]["label_text"]
    assert link["title"] == MARKUP_RUNS["url"]["label_text"]
    assert "MediUX" in texts("url") and MARKUP in texts("url")

    assert texts("url_error") == ["\u00a0Error parsing URL"]
    assert titles("url_error") == [MARKUP_RUNS["url_error"]["label_text"]]

    assert MARKUP_RUNS["kometa"]["label_text"] in texts("kometa")
    assert MARKUP in texts("text")

    assert "Bulk Import" in texts("bulk_import")
    assert ["openBulkImportFile", MARKUP + ".txt"] in built_label_cells["bulk_import"]["calls"]

    for kind in ("url", "kometa", "bulk_import", "text"):
        assert ["deleteRun", "2026-12-21T00:00:00+00:00", MARKUP_RUNS[kind]["label_text"]] \
            in built_label_cells[kind]["calls"]
    assert built_label_cells["url_error"]["calls"] == []


@pytest.mark.unit
def test_a_url_the_server_could_not_read_still_shows_the_parse_error(script):
    """The handler marks an https label it could not parse as url_error, and the cell shows
    Error parsing URL with the label as its title. This reads the script, so it holds where
    node is missing and the label cell tests above skip."""
    cell = _function_source(script, "runLabelCell")
    branch = re.search(r'if \(run\.label_kind === "url_error"\) \{(.*?)\n    \}', cell, re.DOTALL)

    assert branch is not None
    assert "Error parsing URL" in branch.group(1)
    assert re.search(r"\.title\s*=\s*label;", branch.group(1))
    assert "innerHTML" not in branch.group(1)
