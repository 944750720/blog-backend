# Python coding conventions (chj_blog backend)

> **Scope.** Python 3.13, FastAPI + SQLModel + async SQLAlchemy, Celery for out-of-band work.
> Applies to new or modified code. Existing modules don't need a mass migration — migrate touched
> code in the same PR when a real change lands.

**Tooling.** `ruff check .` (rules `E,F,I,UP,B,SIM`, line length 100) and `pyright` (basic mode)
must both pass. Pyright's `include` is `["app", "tests"]` — every source file is already covered,
so there is no allowlist to maintain.

---

## 1. Typing

Use Python 3.13 native types. Treat the legacy `typing` aliases below as deprecated rather than
banned — leave them alone in untouched code, migrate whenever you're already editing the file.

| ❌ Don't | ✅ Do |
|---|---|
| `typing.List`, `typing.Dict`, `typing.Tuple`, `typing.Set` | `list`, `dict`, `tuple`, `set` |
| `typing.Optional[T]`, `typing.Union[A, B]` | `T \| None`, `A \| B` |
| `typing.Sequence`, `typing.Iterable`, `typing.Mapping`, `typing.Callable` | `from collections.abc import Sequence, Iterable, Mapping, Callable` |
| Untyped module-level constants | `from typing import Final` → `_FOO: Final = ...` |
| Type aliases via `=` | `type FooBar = ...` (PEP 695) |
| `TypeVar` + `Generic[T]` | PEP 695 inline type params: `def f[T](...)`, `class C[T](Base):`; bound via `[T: Bound]` |
| String forward-refs in classmethod returns (`-> "ClassName"`) | `from typing import Self` → `-> Self` |

Annotate every public function's parameters and return type. Route handlers included — the
annotation is what FastAPI builds the OpenAPI schema from, so an untyped handler degrades the
generated client too.

### Pyright errors are design feedback — fix the type, not the checker

`cast(...)`, `assert isinstance(...)`, `# type: ignore` and `# pyright: ignore` are the **last**
resort, not the first. Each one silences a single line and leaves the mismatch in place. Exhaust
the steps below first; only when none applies may you reach for an escape hatch, and then it must
carry a comment naming the invariant or upstream defect that makes it safe. An uncommented
`cast` / `ignore` is not acceptable at review.

**1. Delete phantom state in your own model.** Check whether the type carries a state no code path
produces (grep constructors + deserialization). Deleting the bogus state fixes every call site; a
`cast` silences one line and leaves the lie in the model. Test convenience is not a reason to widen
a production type.

**2. Pass the type the third-party signature actually asks for.** The enum member usually *is* the
string you were passing, so the fix costs one import and nothing at runtime.

**3. Narrow a dynamic lookup with an explicit annotation + guard.** Registries resolved by name
can't be checked statically; annotate the binding and let the guard do the narrowing.

**4. Widen the local binding to `Any`.** For genuine gaps in third-party type
information, where no correct value exists to pass. Prefer this over `# type: ignore` — it keeps
the checker on every *other* argument of the call, whereas an ignore comment blanks the whole line.

**5. Only now, `cast` / `ignore` — with a comment.** State what guarantees it, and prefer the narrow
`# type: ignore[error-code]` form over a bare `# type: ignore`. A comment that only restates the
error ("it's an enum") is not a reason; name the invariant, or link the upstream issue.

Do not add local stub files or a `typings/` tree to close such gaps — that moves the unchecked
assertion into a file nobody reads.

---

## 2. Layering — each package owns one job

```
app/
├── main.py       app assembly: middleware, lifespan, router mounting
├── core/         infrastructure: config, db, redis, celery, oauth, security
├── models/       SQLModel tables — persistence shape
├── schemas/      Pydantic request/response bodies — wire shape
├── router/v1/    HTTP surface: parse, inject, delegate, serialise
├── services/     business logic — the only layer that decides anything
└── tasks/        Celery tasks — work that must not block the request
```

**Routers stay thin.** A handler declares its dependencies, calls one service function, and returns.
Business rules, rate limiting, and persistence belong in `services/`.

```python
# ✅ app/router/v1/auth_router.py (docstring omitted) — schema in, service call, schema out.
@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> AuthResponse:
    auth = await auth_service.login_user(
        session=session,
        redis=redis,
        email=body.email,
        password=body.password,
        ip=_client_ip(request),
    )
    return _start_session(response, auth)
```

**Services take their collaborators as parameters.** `session`, `redis`, and the like are passed in
by the router via `Depends`, never fetched from a global inside the service. That keeps services
testable without an app instance.

**Never return a SQLModel table object from a handler.** Convert through the response schema —
`UserResponse.model_validate(user)` — so fields like `password_hash` cannot leak by accident. This
is a security boundary, not a style preference.

---

## 3. Data shapes

- **Pydantic (`schemas/`)** for anything crossing the HTTP boundary: request bodies, response
  bodies. Validation lives here — `EmailStr`, `field_validator`, length limits. Response models get
  `model_config = ConfigDict(from_attributes=True)` so they can be built from ORM objects; never the
  legacy nested `Config` class.
- **SQLModel (`models/`)** for tables only. No business methods.
- **`@dataclass(frozen=True, slots=True)`** for internal carry types, when a service needs to pass a
  bundle of values around.
- **Loose tuples for non-trivial carries are discouraged.** A `tuple[User, bool, bool]` should be a
  named type. Names carry meaning; positions don't.
- **Class-level constants at the top**: `UPPER_SNAKE` attributes, `ClassVar`, compiled regexes go
  immediately after the class docstring, before `__init__`. Constants buried between methods is a
  violation.

---

## 4. File ordering — by data flow

Each module reads top-to-bottom in the order data flows through it:

1. **Imports** — stdlib, third-party, then `app.*`
2. **Module constants** — `Final[T]` values, sentinels
3. **Private helpers used by the public surface** (or place them at the bottom — pick one per file
   and stay consistent)
4. **Public entry points** — the route handlers / service functions the rest of the codebase calls

---

## 5. Helper decomposition & nesting

Split functions until each fits on one screen and does exactly one thing. Prefer a flat happy path:
peel edge cases with early returns, and extract a named helper before a third level of indent
appears.

| Pattern | Example |
|---|---|
| **Pure function: 1 input → 1 output, no hidden state** | `def _client_ip(request: Request) -> str` |
| **Named predicate over inline `if`** — only when the condition is long or reused; a short self-explanatory check stays inline (do not over-abstract) |
| **Early return over nested `if`/`else`** | Guard failures first; keep the success path at indent 0–1 |
| **Extract the shared precondition** | `await _claim_code_slot(redis, email, ip)` as its own function |

```python
# ❌ Don't — nested branches bury the happy path.
async def _resolve(session, email):
    if email:
        user = await get_user(session, email)
        if user is not None:
            if user.is_active:
                return user
    return None

# ✅ Do — early returns; happy path stays flat.
async def _resolve(session, email):
    if not email:
        return None
    user = await get_user(session, email)
    return user if user is not None and user.is_active else None
```

**Reuse before inventing.** Grep `app/core/` and the sibling service before writing a new
`_hash_*` / `_normalize_*` / `_is_*`. Cross-cutting primitives (hashing, token encode/decode,
IP resolution) belong in `core/`; promote on the second call site rather than keeping a private copy.

---

## 6. Errors — one vocabulary

**Raise `HTTPException` for anything a client can cause.** There is no global exception handler in
this app, so a bare `ValueError` reaching the ASGI layer becomes an opaque 500 with a stack trace
in the logs — not the 4xx the caller deserves.

- **Use the `status.HTTP_*` constants**, not bare integers.
- **Don't leak internals in `detail`.** No stack traces, no SQL, no upstream provider payloads.
- **Auth responses must not distinguish "no such account" from "wrong password"** — one message for
  both, or the endpoint becomes a user-enumeration oracle. The same applies to any endpoint keyed on
  an email address.
- **If a global handler is ever added, this section changes.** Until then, the router is responsible
  for producing the status code.

---

## 7. Async discipline

- **Never call a blocking function from an `async def`.** SMTP, `requests`, `time.sleep`, heavy CPU
  work — all of it stalls the entire event loop, not just one request. Push it into a Celery task
  (`send_verification_email.delay(...)`, itself wrapped in `run_in_threadpool` because the
  broker publish blocks) or `fastapi.concurrency.run_in_threadpool`.
- **One `AsyncSession` per request**, injected via `Depends(get_session)`. Don't open a second
  session inside a service; pass the one you were given.
- **`await` every coroutine.** A dropped `await` on a DB write silently does nothing — and ruff will
  not always catch it.
- **Redis pipelines buffer locally**: `pipe.incr(...)` takes no `await`; only `await pipe.execute()`
  performs I/O. A pipeline is not a transaction — it batches round trips, it does not roll back.
- **Celery tasks are sync functions in a separate process.** They cannot see `request.state` or the
  request's DB session, so pass everything they need as serialisable arguments.

---

## 8. Configuration & singletons

Settings come from `app.core.config.settings`, a nested `BaseSettings` tree
(`settings.app`, `settings.jwt`, `settings.email`, …).

- **Never read `os.environ` outside `core/config/`.** Add a field to the matching module in
  `core/config/modules/` instead — that keeps validation and defaults in one place.
- **No secrets in code or defaults.** Anything credential-shaped is a required field with no default,
  so a missing value fails loudly at startup rather than silently using a placeholder in production.
- **Process-wide singletons use `@functools.cache` on a no-arg factory**, not a manual
  `_singleton: T | None = None` dance.
- **Inject at the composition root.** Build clients in the lifespan handler, a factory, or a
  `Depends` provider — not inside a nested `if` in business logic.

---

## 9. Logging

Use loguru, imported directly. Never introduce `logging.getLogger(__name__)`, never `print`.

```python
from loguru import logger

logger.info("Verification email sent to {}", to_email)
```

- **Use loguru's `{}` placeholders, not f-strings.** Formatting is then deferred until the record is
  actually emitted, and the message stays groupable by template.
- **Levels:** `info` = business events, `warning` = recoverable anomalies, `error` = failures needing
  triage, `debug` = local only.
- **Never log secrets.** No passwords, tokens, verification codes, or full `Authorization` headers.
  Log the email or user id instead of the payload.

---

## 10. Self-explanatory code & comments

**Code should speak for itself.** Comments explain *why*, rarely *what*. If logic needs a comment to
be understood, refactor first (extract function, name the variable, use the type system).

- **Module docstring**: brief summary; spec details go here once, not per-function.
- **Inline comments**: 2–3 lines max. If removing one wouldn't confuse a reader, remove it.
- **Design rationale does not live in comments.** State the conclusion in one line; the argument goes
  in the PR description.

**Comments that MUST exist:** counter-intuitive optimizations, external knowledge references (with
links), tech debt / workarounds (paired with `TODO`), invisible failure modes, cross-file contracts.

---

## 11. Tests

`pytest` + `pytest-asyncio`. New behaviour gets a `@pytest.mark.parametrize` covering edge cases.

```python
# tests/test_patterns.py
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("octo", "octo"),
        ("John Doe", "John_Doe"),
        ("  a.b-c  ", "a_b_c"),
        ("ＡＢｃ１", "ABc1"),
        ("李雷", ""),
        ("x" * 40, "x" * 30),
    ],
)
def test_to_username(raw: str, expected: str) -> None:
    assert to_username(raw) == expected
```

- **Parametrize edge cases together**, not as separate test functions.
- **Test the contract, not the implementation.**
- **`asyncio_mode = "auto"` is set in `pyproject.toml`** — async tests need no marker.
- **Fake the collaborators, don't reach the network.** Services take `session` / `redis` as
  parameters precisely so a test can pass a double.
- **Security behaviour gets a test**: expiry, rate limits, single-use codes, and "does this response
  reveal whether the account exists".

---

## 12. No over-defensive fallbacks

Once a guard has established an invariant, trust it. Don't re-defend the same fact with `getattr`
defaults, `or` fallbacks, or redundant re-checks — they hide bugs and imply the earlier guard was
wrong.

```python
# ❌ Don't — after the None guard, `user.email` is known to exist.
def _label(session, user_id):
    user = get_user(session, user_id)
    if user is None:
        return None
    return getattr(user, "email", "") or "unknown"

# ✅ Do — early return owns the edge case; the happy path is direct.
def _label(session, user_id):
    user = get_user(session, user_id)
    if user is None:
        return None
    return user.email
```

**Rules.**

- **One guard, then trust.** `Depends(get_current_user)` already rejected the anonymous case — the
  handler body must not re-check `if user is None`.
- **Short-circuit order is still required** for the *first* guard (`x is None or x.field ...`) —
  that is real safety, not over-defense.
- **Fail loud on broken contracts.** Prefer `AttributeError` / `KeyError` over silent defaults when
  the object is supposed to have the field.

### Exception breadth — one soft-fail boundary, not two

A broad `except` that logs and continues converts a real failure into a value **indistinguishable
from a legitimate empty result**. Pick one boundary that absorbs failure and make every other layer
fail loud.

- **One soft-fail boundary per path.** Config, import, and construction failures fail loud. Runtime
  degradation lives at exactly one layer — don't have both a helper and its caller absorb the same
  error.
- **A soft-fail must be distinguishable from a legitimate empty result.** If `except: return []`
  yields the same value as "nothing to do", pin the difference with a test that drives the failure
  path and asserts state is untouched.
- **Never soft-fail a side effect the caller was told succeeded.** `email_task` lets Celery's
  `autoretry_for` re-raise an SMTP error as a retry, failing loud once retries are exhausted; that is
  acceptable only because the send is already out-of-band. A synchronous path that swallows a
  failed write and returns 200 is not.
- **Narrow catches with a stated reason stay.** A per-item `except Exception` that logs the item
  identity and continues is a triage tool, not over-defense.

---

## 13. Reduce `None` — unless `None` is genuinely the better model

`None` is fine when the domain really has an "absent" case (an OAuth provider that returns no
avatar). It is a liability when it stands in for *empty*, *not ready yet*, or *no match* — each of
those forces a truthiness check at every call site, and the checks silently diverge.

Prefer, in this order:

**1. A better default value.** Empty collection, zero, or empty string instead of `None`, when
`None` would only ever mean "nothing yet".

```python
# ❌ Don't — every reader must decide what None means and re-normalise it.
def __init__(self, tags: list[str] | None = None):
    self.tags = tags or []

# ✅ Do — the empty case is representable in the type itself.
def __init__(self, tags: tuple[str, ...] = ()):
    self.tags = tags
```

**2. Validate at the boundary; pass ready objects inward.** Build the fully-formed object once, at
the system edge, so core code never re-checks. A parameter annotated non-`None` but defaulted to
`None` is the worst of both — the annotation lies and every method still guards.

**3. Raise instead of returning `None`.** A named exception says what went wrong; a `None` return
says only "something". For anything a client can cause that means `HTTPException` (§6), in the
service as much as in the router; a named domain error (`OAuthLoginRejected`) is for the case where
the router must map the outcome to something other than a JSON error, such as a redirect. This
also keeps the signature honest.

**4. Model the states explicitly.** When an operation has genuinely different outcomes, give each one
a name (a `StrEnum` result tag, a small frozen dataclass) so callers branch on *which* case rather
than on emptiness.

**When `None` stays.** Keep it for real absence with no sensible zero: an avatar the provider didn't
supply, an optional profile field. Don't invent a sentinel (`-1`, `""`, `MISSING`) just to avoid the
word `None` — that trades one unchecked convention for a worse one.

---

## 14. Things this doc deliberately does NOT cover

- **Frontend conventions** — see `blog-frontend/CLAUDE.md`.
- **Alembic migration review** — `alembic/versions` is excluded from pyright; migrations are
  reviewed for data safety, not style.
- **Deployment / Docker.**

---

## 15. When this doc updates

- **Adding a rule**: it must describe a pattern that actually recurs in this repo, with at least one
  concrete instance cited. Single-PR opinions don't ship here.
- **Removing a rule**: equally cite the case for retirement. Don't accumulate dead style.
- **Keep labelled examples current.** A snippet labelled with an `app/` path must match that code;
  when the code changes shape, update the snippet.
