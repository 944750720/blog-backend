## Coding conventions

> **Scope.** Target Python 3.12 style for new or modified code. Existing modules don't need
> to mass-migrate — migrate touched code in the same PR when a real change lands.
>
> A repository may add its own sections on top of these in its own
> `docs/coding_conventions.md`, and names its concrete packages there (the shared utility
> package, the constants package, the type checker's allowlist). Without such a file, map
> each role to the repo's actual package; skip a rule whose subject does not exist.
> Sections are cited by title, never by number.

### Typing

For new or modified code, use Python 3.12 native types. Treat the legacy `typing` aliases below as deprecated rather than banned — leave them alone in untouched code, but migrate to native types whenever you're already editing the file for a real reason.

| ❌ Don't | ✅ Do |
|---|---|
| `typing.List`, `typing.Dict`, `typing.Tuple`, `typing.Set` | `list`, `dict`, `tuple`, `set` |
| `typing.Optional[T]`, `typing.Union[A, B]` | `T \| None`, `A \| B` |
| `typing.Sequence`, `typing.Iterable`, `typing.Mapping`, `typing.Callable` | `from collections.abc import Sequence, Iterable, Mapping, Callable` |
| Untyped module-level constants | `from typing import Final` → `_FOO: Final = ...` |
| Type aliases via `=` | `type FooBar = ...` (PEP 695) |
| `TypeVar` + `Generic[T]` / `class C(Generic[T])` | PEP 695 inline type params: `def f[T](...)`, `class C[T](Base):`; bound via `[T: Bound]` |
| String forward-refs in classmethod returns (`-> "ClassName"`) | `from typing import Self` → `-> Self` |

#### Type-checker errors are design feedback — fix the type, not the checker

`cast(...)`, `assert isinstance(...)`, `# type: ignore` and `# pyright: ignore` are the **last** resort, not the first. Each one silences a single line and leaves the mismatch in place. Exhaust the steps below first; only when none of them applies may you reach for an escape hatch, and then it must carry a comment naming the invariant or upstream defect that makes it safe. An uncommented `cast` / `ignore` is not acceptable at review.

Work through these in order:

**1. Delete phantom state in your own model.** Check whether the type definition carries a redundant state no code path produces (grep constructors + deserialization). Deleting the bogus state fixes every call site; a `cast` silences one line and leaves the lie in the model. Test convenience is not a reason to widen a production type.

```python
# ❌ Don't — "" is never produced; cast papers over it at every lookup.
status: OrderStatus | Literal[""] = Field(default="")
label = STATUS_LABEL[cast(OrderStatus, order.status)]

# ✅ Do — delete the phantom state; the type checker narrows naturally.
status: OrderStatus
label = STATUS_LABEL[order.status]
```

**2. Pass the type the third-party signature actually asks for.** Library MIME / enum parameters are the common case — the enum member usually *is* the string you were passing, so the fix costs one import and nothing at runtime.

```python
# ❌ Don't — an ignore where a real value exists.
Attachment(file_path=path, content_type="application/pdf")  # type: ignore[arg-type]

# ✅ Do — MediaType is a StrEnum, so the member IS "application/pdf".
from somelib import MediaType

Attachment(file_path=path, content_type=MediaType.APPLICATION_PDF)
```

**3. Only now, `cast` / `ignore` — with a comment.** State what guarantees it, and prefer the narrow `# type: ignore[error-code]` form over a bare `# type: ignore`. A comment that only restates the error ("it's an enum") is not a reason; name the invariant, or link the upstream issue.

Do not add local stub files or a `typings/` tree to close such gaps — that moves the unchecked assertion into a file nobody reads. This whole section applies to files the PR touches; untouched files keep whatever they have.

### Internal data shape

Pydantic only at I/O boundaries. Internal carry types are `@dataclass(frozen=True, slots=True)`.

```python
# I/O boundary — Pydantic, frozen via ConfigDict
class OrderResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    order_id: int
    customer_id: int
    ...

# Internal carry type — dataclass with slots
@dataclass(frozen=True, slots=True)
class _NormalizedItem:
    sku: str | None
    name: str | None
    price_max: float | None
    price_min: float | None
    quantity: int

    @classmethod
    def from_record(cls, record: ItemRecord) -> Self:
        ...
```

**Rules (target shape for new code).**

- **Pydantic for**: API request / response bodies, persisted JSON shapes, config that needs validation. For new Pydantic models, prefer `model_config = ConfigDict(frozen=True)`; never the legacy nested `Config` class.
- **`@dataclass(frozen=True, slots=True)` for**: pipeline carry types, internal aggregation buckets, predicate inputs.
- **Loose tuples for non-trivial carries are discouraged.** A `tuple[Row, bool, bool]` should be a `_MatchCandidate(row, matched_by_id, matched_by_name)`. Names carry meaning; positions don't.
- **Class-level constants at the top**: class constants (`UPPER_SNAKE` attributes, `ClassVar`, compiled regexes) MUST be placed immediately after the class docstring and before `__init__`. Constants buried between methods is a violation.
- **Class-level helpers**: derive via `@property`; constructor variants via `@classmethod`.

### File ordering — by data flow

Each module reads top-to-bottom in the order data flows through it:

1. **API boundary** — public Protocols, public dataclasses callers depend on
2. **Internal state types** — frozen-slots dataclasses that carry data through the pipeline
3. **Constants** — `Final[T]` values, frozensets, sentinels
4. **Public orchestration** — the few entry points the rest of the codebase calls
5. **Private helpers** — pure functions, named predicates, normalisation primitives

### Helper decomposition & nesting

Split functions until each one fits on one screen and does exactly one thing. Prefer a flat happy path: peel edge cases with early returns, and extract a named helper before a third level of indent appears. Wire collaborators at the composition root (see *Module-level singletons & dependency-injectable defaults*), not inside nested blocks.

| Pattern | Example |
|---|---|
| **Pure function: 1 input → 1 output, no hidden state** | `def _normalize_email(email: str) -> str \| None` |
| **Named predicate over inline `if`** — only when the condition is long, hard to read at a glance, or reused across call sites; a short self-explanatory check stays inline (do not over-abstract) | `def _is_expired(token: Token, now: datetime) -> bool` |
| **Early return over nested `if`/`else`** | Guard failures first; keep the success path at indent 0–1 |
| **State mutation = method on the owning class** | `bucket.add_match(match)` (not `_add_to_bucket(bucket, match)`) |
| **Dict-keyed dedup for composite identity** | `dict[(user_id, org_id, role)] = candidate` |

```python
# ❌ Don't — nested branches bury the happy path.
def _resolve(entry, repo):
    if entry is not None:
        if entry.key:
            row = repo.lookup(entry.key)
            if row is not None:
                return row.id
    return None

# ✅ Do — early returns; happy path stays flat.
def _resolve(entry, repo):
    if entry is None or not entry.key:
        return None
    row = repo.lookup(entry.key)
    return row.id if row is not None else None
```

**Reuse before inventing.** Grep the repo's shared utility package before writing a new `_normalize_*` / `_parse_*` / `_is_*`. Shared primitives live there, grouped by kind (text normalisation, regex — see *Normalisation primitives*, dates / numbers / collections); sentinels live in the constants package. Promote a helper to the shared package on its second call site — do not keep a private copy per module. Domain-specific orchestration stays in its own module.

### Normalisation primitives

For external text with encoding noise (scraped, OCR / PDF-extracted, user-entered identifiers and names):

- **`unicodedata.normalize("NFKC", x)` directly.** Don't roll your own folding.
- **Whitespace**: `"".join(value.split())` to strip everywhere (identifiers, codes); `" ".join(... .split())` to collapse runs (free text, names).
- **Blank sentinels** live in one shared constant, imported — not copied per file. NFKC folds full-width `－` to ASCII `-`, so no separate entry is needed.
- **Case fold only at the lookup point.** Preserve case in carry types for faithful audit displays.
- **Regex patterns live in a dedicated module.** Don't inline `re.compile(...)` or `re.findall(r"...", ...)` with a raw pattern in business logic. Define the pattern as a module-level `PATTERN_XXX` constant and, when the call site only needs a count or extraction, add a thin wrapper function next to the pattern (e.g. `count_postal_codes`, `extract_order_number`). Import the function — not the raw pattern — at the call site.
- **When the repo's type checker uses an explicit allowlist** (e.g. `[tool.pyright] include`), every source file you create or modify goes on it — tests, non-Python assets and generated / vendored files excepted. Keep entries sorted within each directory group.

### Module-level singletons & dependency-injectable defaults

Process-wide singletons use `@functools.cache` on a no-arg factory function. Default external clients constructed in `__init__` via the `or` short-circuit.

```python
class UserRepository:
    def __init__(
        self,
        table: str = _DEFAULT_USER_TABLE,
        client: DatabaseClient | None = None,
    ):
        self._table = table
        self._client = client or DatabaseClient()
        ...

@functools.cache
def get_user_repository() -> UserRepository:
    return UserRepository()
```

- **`@functools.cache` on no-arg singleton factories.** Replaces the manual `_singleton: T | None = None` dance.
- **`self._client = client or DefaultClient()` in `__init__`.** Tests pass `client=fake_client`; real callers get the default.
- **Inject at the composition root, not inside nested control flow.** Build or look up repositories / clients / caches in `__init__`, a factory, or the public orchestrator — then pass them into helpers. Do not nest `Client()`, `get_*()`, or ad-hoc wiring inside deep `if` trees; that couples control flow to construction and blocks early-return flattening (see *Helper decomposition & nesting*).
- **Tests that call a cached factory indirectly must call `get_user_repository.cache_clear()` in setup/teardown**, otherwise the cached real client leaks across test cases and bypasses the injected fake.

### Comments are opt-in

**Never add a comment on your own initiative.** Comments are opt-in: one may be written only when a human author writes it, or when a human explicitly asks for it. An agent editing the repo adds no comments — not to explain a change, not to justify a design, not to label a section. When a comment feels necessary, refactor instead: extract a function, name a variable, use the type system.

The single exception is a comment another rule here mandates — the invariant note on a `cast` / `# type: ignore` (see *Typing*). That one is requested by the convention, not added on your own initiative.

- **Existing comments**: leave them as they are, unless the code they describe changed or a human asks for the edit.
- **Removing comments**: only when a human asks, or when the comment now contradicts the code you just changed.

#### Docstrings

Docstrings are outside the opt-in rule. Public interfaces — anything callers outside the module use — MUST carry one in this shape: a one-line summary, one short line per parameter, one short line for the return value.

```python
def resolve_user_ids(rows: Sequence[UserRow], strict: bool) -> list[UserId]:
    """Map imported rows to canonical user ids.

    Args:
        rows: Imported rows to resolve, in delivery order.
        strict: When true, an unmapped row raises instead of being skipped.

    Returns:
        Canonical user ids in the order their rows appear, duplicates removed.
    """
```

Private helpers need no docstring; when they carry one, it follows the same shape. Module docstrings stay a brief summary — spec details go there once, not per function.

### Tests parametrise everything

New behaviour gets a `@pytest.mark.parametrize` covering edge cases.

```python
@pytest.mark.parametrize(
    "code, expected",
    [
        ("AB-123", "AB-123"),
        (" AB-123 ", "AB-123"),
        ("ＡＢ－１２３", "AB-123"),
        ("", None),
        ("-", None),
        ("—", None),
    ],
)
def test_normalize_code(code: str, expected: str | None) -> None:
    assert _normalize_code(code) == expected
```

- **Synthetic fixtures over real-world fixtures** when possible.
- **Parametrize edge cases together**, not as separate test functions.
- **Test the contract, not the implementation.**
- **Reverse tests are opt-in.** A test pins down what the code must do. Never add a case whose only point is that something is absent — a helper no longer exists, a rejected approach was not taken, a string no longer appears, behaviour nobody specified — unless a human explicitly asks for that case. When the code goes, its tests go with it. Assertions about order or position (`index(a) < index(b)`) are not absence proofs and are unaffected.

### No over-defensive fallbacks

Once a guard has established an invariant, trust it. Don't re-defend the same fact with `getattr` defaults, `or` fallbacks, or redundant re-checks — they hide bugs and imply the earlier guard was wrong.

```python
# ❌ Don't — after `n is None or n.weight <= 1: return None`, weight is known > 1.
#    getattr / or / final `insts > 1` are dead defense.
def _sub_size(tree, node_id):
    n = tree.find(node_id)
    if n is None or n.weight <= 1:
        return None
    insts = int(getattr(n, "weight", 1.0) or 1.0)
    return f"{insts} insts" if insts > 1 else None

# ✅ Do — early return owns the edge cases; the happy path is direct.
def _sub_size(tree, node_id):
    n = tree.find(node_id)
    if n is None or n.weight <= 1:
        return None
    return f"{int(n.weight)} insts"
```

**Rules.**

- **One guard, then trust.** After `n is None or n.weight <= 1: return None`, use `n.weight` directly — not `getattr` / `or 1.0` / a second `insts > 1` check. (Rare float→int edges: fix the type, don't paper over it.)
- **Short-circuit order is still required** for the *first* guard (`n is None or n.weight ...`) — that is real safety, not over-defense.
- **Fail loud on broken contracts.** Prefer `AttributeError` / `TypeError` over silent defaults when the object is supposed to have the field.

#### Exception breadth — one soft-fail boundary, not two

The rules above are about re-defending a fact inside one function. This one is about layers: a broad `except` that logs and continues converts a real failure into a value **indistinguishable from a legitimate empty result**. Pick one boundary that absorbs failure and make every other layer fail loud.

```python
# ❌ Don't — the factory swallows a missing required dependency, so a broken
#    install reports as "the feature is off". The caller's own except then
#    hides it a second time, on the same path.
def get_scoring_client() -> ScoringClient | None:
    try:
        from pkg import LibraryClient  # required dep
        return LibraryClient()
    except Exception:
        logger.warning("scorer unavailable")
        return None

# ✅ Do — import / construction fails loud. The single soft boundary is the
#    runtime call, and it degrades to a stated, safe outcome.
def get_scoring_client() -> ScoringClient:
    # Required dep: a missing/broken install must raise at construct time.
    from pkg import LibraryClient

    return LibraryClient()


class LibraryClient:
    def score(self, candidates, *, context) -> Score:
        try:
            ...
        except Exception:
            logger.exception("[score] library scoring failed; approving nothing")
            return Score(verdicts={}, complete=False)
```

**Rules.**

- **One soft-fail boundary per path.** Config / import / construction failures fail loud. Runtime degradation lives at exactly one layer — don't have both the library and its caller absorb the same error.
- **A soft-fail must be distinguishable from a legitimate empty result.** If `except: return []` yields the same value as "nothing to do", pin the difference with a test that drives the failure path (a raising fake) and asserts state is untouched — otherwise a silent no-op is invisible.
- **Judge a fail-closed layer by direction, not by count.** Two layers absorbing the same error is fine when every path errs only toward doing *less* — a reviewer step that can only fail to approve may be fail-closed twice. What is banned is absorbing a failure that could ship wrong data or mask a broken install.
- **Narrow catches with a stated reason stay.** A per-item `except Exception` that logs the item identity and continues (`logger.warning(f"rule {rule.name!r} raised {exc!r}", exc_info=True)`) is a triage tool, not over-defense — follow the repo's own logging conventions for levels.
- **Domain guards are not fallbacks.** Checksum / threshold / I/O validation that returns the input unchanged so downstream review still flags it is a deliberate guard. Don't delete it as "dead defense".

### Reduce `None` — unless `None` is genuinely the better model

`None` is fine when the domain really has an "absent" case (a document recorded no end page; an upstream API reported no supplier). It is a liability when it stands in for *empty*, *not ready yet*, or *no match* — every one of those meanings forces a truthiness check at each call site, and the checks silently diverge.

Prefer, in this order:

**1. A better default value.** Empty collection, zero, or empty string instead of `None`, when `None` would only ever mean "nothing yet".

```python
# ❌ Don't — every reader must decide what None means and re-normalise it.
image_cache_var = ContextVar("image_cache_var", default=None)
def __init__(self, ..., raw_text: str | None):
    self.raw_text = raw_text or ""

# ✅ Do — the empty case is representable in the type itself.
image_cache_var: ContextVar[tuple[str, ...]] = ContextVar("image_cache_var", default=())
def __init__(self, ..., raw_text: str):
    self.raw_text = raw_text
```

**2. Validate at the boundary; pass ready objects inward.** Build the fully-formed object once, at the system edge, so core code never re-checks. A parameter annotated non-`None` but defaulted to `None` is the worst of both — the annotation lies and every method still guards.

```python
# ❌ Don't — a fake optional; subclasses read attributes anyway, guarded by `if not self.document`.
document: Document = None,  # type: ignore[assignment]

# ✅ Do — required at construction; all downstream attribute access is unconditional.
document: Document,
```

**3. Raise instead of returning `None`.** A named exception says what went wrong; a `None` return says only "something". This also keeps the signature honest — the return type stops advertising a case the caller must handle.

```python
# ✅ A missing session is a wiring bug, not a value.
def _get_session_dir() -> str:
    try:
        return session_dir_var.get()
    except LookupError as exc:
        raise SessionNotReady("session must be initialized before rendering") from exc
```

**4. Model the states explicitly.** When an object has genuinely different modes, give each one a name so invalid states are hard to express. A matcher returns a tagged result rather than `dict | None`, so callers branch on *which tier matched* instead of on emptiness:

```python
class MatchTier(Enum):
    EXACT = "exact"
    NORMALIZED = "normalized"
    FUZZY = "fuzzy"
    NONE = "none"

@dataclass(frozen=True, slots=True)
class ProductMatch:
    tier: MatchTier
    entry: dict | None = None
```

**5. Null object for optional collaborators.** An optional dependency typed `X | None` pushes an `if dep is not None:` into every use, and the `else:` branch tends to grow a second implementation. A no-op / always-miss collaborator injected at the boundary removes the branch. Treat this as the preferred direction when such a branch appears, not as an existing precedent to copy.

**When `None` stays.** Keep it for real absence with no sensible zero: an unparsed date, an optional note that was not emitted, an end page the upstream never reported. Don't invent a sentinel (`-1`, `""`, `MISSING`) just to avoid the word `None` — that trades one unchecked convention for a worse one.

