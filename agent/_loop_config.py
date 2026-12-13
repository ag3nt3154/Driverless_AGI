"""agent/_loop_config.py — dataclasses for the agent loop.

Extracted verbatim from agent/loop.py so the loop orchestrator stays under the
500-line cap. Only agent/loop.py imports from this module; external importers
keep using `from agent.loop import AgentConfig, ...` (re-exported there).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from agent.board_client import BoardSession

from agent.expression import ExpressionSnapshot
from agent.process_state import ProcessSnapshot

DEFAULT_MEMORY_ROOT = Path(r"G:\My Drive\black_grimoire")


def resolve_memory_root(configured: Path | None) -> Path:
    """Central memory store root: configured value, else the machine default."""
    return (configured if configured is not None else DEFAULT_MEMORY_ROOT).resolve()


def unattended_ask_user(question: str, options: list[dict], timeout: "float | None") -> str:  # noqa: ARG001
    """Default on_ask_user when no person can answer (headless CLI, tests): the recommended
    option, else the first one, so ordinary questions keep the session moving.

    It is NOT consent: approval options put "allow" first, so approval gates must check
    `can_ask_person` and deny when this default is the answerer."""
    return next(
        (o["label"] for o in options if o.get("recommended")),
        options[0]["label"] if options else "",
    )


unattended_ask_user.unattended = True  # type: ignore[attr-defined]


def can_ask_person(callbacks) -> bool:
    """True if `callbacks.on_ask_user` can reach a person: it exists and is not marked
    unattended. Approval gates (app permission, sensitive actions, rpa_run confirms,
    rpa_run confirms) deny when this is False."""
    ask = getattr(callbacks, "on_ask_user", None) if callbacks is not None else None
    return ask is not None and not getattr(ask, "unattended", False)


@dataclass
class CompactionResult:
    did_compact: bool
    generation: int = 0
    summary_content: str | None = None
    removed_count: int = 0


_NO_COMPACTION = CompactionResult(did_compact=False)


@dataclass
class AgentConfig:
    model: str = "gpt-4o"
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""  # always set by agent.config_loader.resolve_model_config
    system_prompt: str = ""  # loaded from files at AgentLoop init time if empty
    thread_id: str | None = None
    thinking: str = "none"  # "none" | "low" | "medium" | "high"
    # Compaction (Pi-style)
    context_window: int = 128_000     # model's hard token limit
    reserve_tokens: int = 16_384      # headroom for summary response + next reply
    keep_recent_tokens: int = 20_000  # tail kept verbatim (token budget)
    # Project scope
    project_path: Path = field(default_factory=lambda: Path(".").resolve())
    # Memory root — central memory store (contains wiki/). None → DEFAULT_MEMORY_ROOT.
    memory_root: Path | None = None
    # Autonomous mode: True when the session is running as a scheduled/autonomous task.
    # Prevents self-modification of the schedule (schedule tools hidden).
    autonomous: bool = False
    # Worker model (cheaper LLM for sub-agents); None = use this config as-is
    worker_config: AgentConfig | None = field(default=None)
    # Advanced model (stronger LLM for planning/complex reasoning); None = use this config as-is
    advanced_config: AgentConfig | None = field(default=None)
    # Active plan file persisted in system prompt
    active_plan_file: str | None = None
    # Human-readable label from the config catalog (e.g. "GPT-4o (OpenAI)")
    display_name: str = ""
    # Resolved model ID from the catalog (e.g. "gpt-4o-openai"). Set by resolve_model_config.
    # Used by the TUI to update sidebar state when /wd triggers a project switch.
    model_id: str = ""
    # Continuation: max times the harness injects "continue" before giving up
    max_continuations: int = 10
    # GUI only: max open model-spawned peer agents; at the limit the LRU idle
    # done peer is closed.
    max_spawned_agents: int = 4
    # Ghost-response retries: how many times to silently retry an API call that
    # returns content=None with zero token usage before surfacing an error.
    null_response_retries: int = 3
    # Transient API error retries: how many times to retry on 429/5xx/connection
    # errors before propagating the exception. Independent of null_response_retries.
    api_error_retries: int = 3
    # Send cache_prompt: true in extra_body — enables prompt caching on OpenRouter.
    cache_prompt: bool = True
    # Let the model return several tool calls per response (saves round trips).
    # Turn off globally or per model for providers that reject the flag.
    parallel_tool_calls: bool = True
    # Streaming: consume the API response as a chunk stream, firing per-delta
    # callbacks. Dataclass default is False so direct AgentConfig() construction
    # (tests, benchmarks) keeps the blocking path; config_loader defaults the
    # config-file value to True, so all real entry points stream unless
    # .dagi/config.yaml sets `stream: false` (globally or per-model).
    stream: bool = False
    # bash_backend: previously controlled whether BashTool was replaced by an injected tool.
    # Now a no-op for tool registration — both BashTool and any injected tool are always
    # registered. Kept for config file backwards compatibility.
    bash_backend: str = "subprocess"
    # Accessible tools: None = all tools available; list = only named tools registered.
    tools: list[str] | None = None
    # Disabled tools: tools to remove from the registry even when `tools` is None.
    disabled_tools: list[str] | None = None
    # Sandbox mode: when True, file tools have no path restrictions (allowed_roots=None).
    sandbox_mode: bool = False
    # Code mode: register the `code` tool (one script chaining tool calls). config_loader
    # defaults the config-file value to True; this dataclass default keeps tests and
    # benchmarks unchanged.
    code_mode: bool = False
    # Computer use: register the computer_use_* tools (list_windows, inspect_window,
    # interact_with_window, wait_for_window_state) (desktop +
    # Firefox control via rpa/). config_loader defaults the config-file value to False
    # (global only, like code_mode) — this dataclass default keeps tests unchanged.
    computer_use: bool = False
    # Benchmark/sandbox environment preamble injected at the TOP of the system prompt.
    system_prompt_preamble: str = ""
    # OpenRouter provider routing: ordered list of provider slugs to try in sequence
    # (e.g. ["Anthropic", "Together"]). None means use OpenRouter's default load balancing.
    # Sent as extra_body["provider"]["order"] — ignored by non-OpenRouter endpoints.
    provider_order: list[str] | None = None
    # Path to a Python script that exports a configured openai.OpenAI `client` and
    # an optional `request_kwargs` dict spread into .create() calls.
    # When set, api_key/base_url are ignored for client construction.
    client_script: str | None = None
    # Extra kwargs spread into chat.completions.create() — loaded from client_script
    # or set directly. Harness-managed keys (model, messages, tools, stream) take precedence.
    request_kwargs: dict = field(default_factory=dict)
    # Scheduler: override the ask_user timeout (seconds). None = use default (300s).
    # Set to 60 by the scheduler runner for fully autonomous execution.
    ask_user_timeout: int | None = None
    # External service URLs (e.g. {"doc_converter": "http://localhost:8100"}).
    # Loaded from the `services` block in .dagi/config.yaml.
    services: dict[str, str] = field(default_factory=dict)
    expression_interval: float = 1.0
    # Active Python environment detected at startup (e.g. "conda:dagi" or "venv:/path")
    # Set by config_loader._detect_python_env()
    python_env: str = ""
    # Reader: max output tokens for the reader subprocess. None = derive from reserve_tokens.
    # Loaded from YAML `max_output_tokens` at entry or top level. An explicit value only
    # tightens the output reservation — it never widens beyond reserve_tokens.
    max_output_tokens: int | None = None
    # Oversized tool output / read results keep this many chars at each end
    # (head + marker + tail). Clamped so head + tail stay under reserve_tokens / 2.
    truncate_edge_chars: int = 4000
    # Image input configuration (Section 8 of image-input-implementation-plan.md)
    supports_images: bool | None = None  # None=unknown (permit attempt), True=permit, False=block
    image_input_max_images_per_message: int = 4
    image_input_max_image_bytes: int = 8 * 1024 * 1024  # 8 MiB
    image_input_max_pixels: int = 24_000_000
    image_input_max_request_image_bytes: int = 20 * 1024 * 1024  # 20 MiB
    image_input_detail: str | None = None  # omitted by default; "low", "high", "auto" if set
    image_input_estimated_tokens_per_image: int = 1024

    def __post_init__(self) -> None:
        if self.supports_images is not None and not isinstance(self.supports_images, bool):
            raise ValueError(f"supports_images must be bool or None, got {type(self.supports_images).__name__}")
        _IMG_POS_INTS = {
            "image_input_max_images_per_message": self.image_input_max_images_per_message,
            "image_input_max_image_bytes": self.image_input_max_image_bytes,
            "image_input_max_pixels": self.image_input_max_pixels,
            "image_input_max_request_image_bytes": self.image_input_max_request_image_bytes,
            "image_input_estimated_tokens_per_image": self.image_input_estimated_tokens_per_image,
        }
        for name, val in _IMG_POS_INTS.items():
            if not isinstance(val, int) or val <= 0:
                raise ValueError(f"{name} must be a positive integer, got {val!r}")
        _VALID_DETAILS = (None, "low", "high", "auto")
        if self.image_input_detail not in _VALID_DETAILS:
            raise ValueError(f"image_input_detail must be one of {_VALID_DETAILS}, got {self.image_input_detail!r}")


@dataclass
class AgentCallbacks:
    """Optional observer hooks for the agent loop. All default to no-ops so the
    CLI path pays zero cost. The UI wires these to queue events for live updates."""
    on_tool_start:     Callable[[str, str, str], None]          = field(default=lambda n, d, a: None)
    on_tool_end:       Callable[[str, str], None]               = field(default=lambda n, r: None)
    on_assistant_text: Callable[[str], None]                    = field(default=lambda t: None)
    on_token_update:   Callable[[int, int, float | None, int, int], None] = field(default=lambda i, o, c, t, ca=0: None)
    on_iteration:      Callable[[int], None]                    = field(default=lambda cur: None)
    on_done:           Callable[[str], None]                    = field(default=lambda r: None)
    on_handoff:        Callable[[], None]                       = field(default=lambda: None)
    on_error:          Callable[[Exception], None]              = field(default=lambda e: None)
    on_api_call:       Callable[[list], None]                   = field(default=lambda msgs: None)
    on_reasoning:      Callable[[str], None]                    = field(default=lambda text: None)
    on_compaction:     Callable[[int, int, str, bool], None]    = field(default=lambda kept, removed, summary, fallback: None)
    on_compaction_started: Callable[[], None]               = field(default=lambda: None)
    on_model_switch:   Callable[[str, str], None]               = field(default=lambda f, t: None)
    on_expression_changed: Callable[[ExpressionSnapshot], None] = field(
        default=lambda snapshot: None
    )
    on_process_state_changed: Callable[[ProcessSnapshot], None] = field(
        default=lambda snapshot: None
    )
    on_ask_user:       Callable[[str, list, "float | None"], str] = field(
        default=unattended_ask_user  # not consent: see can_ask_person
    )
    # Factory for subagent stdout relay: takes subagent_type, returns per-event callback.
    # None in headless / CLI mode — subagent output is not relayed.
    on_subagent_event_factory: Callable[[str], Callable[[str], None]] | None = None
    # Pause-on-error: when True, transient API errors that exhaust retries pause the loop
    # instead of raising. The TUI sets this True and wires on_pause to re-enable input.
    # CLI and subagents leave it False so existing raise behaviour is fully preserved.
    on_pause:       Callable[[], None] = field(default=lambda: None)
    supports_pause: bool               = False
    # Fired when the harness injects a "continue" prompt because the response had no exit flag.
    # Args: (current_count, max_continuations)
    on_continue_injected: Callable[[int, int], None] = field(default=lambda cur, mx: None)
    # Fired when a plan is rendered for interactive review (ShowPlanTool, interactive mode only).
    on_plan_shown: Callable[[], None] = field(default=lambda: None)
    # Streaming (config.stream=True only). on_stream_start fires before the first
    # chunk, on_stream_end always fires when consumption stops (even on error).
    # Deltas carry the raw incremental string for that chunk. The existing
    # on_assistant_text / on_reasoning still fire once afterward with full text.
    on_stream_start:         Callable[[], None]    = field(default=lambda: None)
    on_stream_end:           Callable[[], None]    = field(default=lambda: None)
    on_assistant_text_delta: Callable[[str], None] = field(default=lambda t: None)
    on_reasoning_delta:      Callable[[str], None] = field(default=lambda t: None)
    board: "BoardSession | None" = None
    # GUI main agent only: (slug, task, close_on_done) -> result text. None everywhere else.
    spawn_agent: "Callable[[str, str, bool], str] | None" = None
    # Show file in the GUI viewer (path, optional line number)
    on_show_file: Callable[[str, int | None], None] = field(
        default=lambda path, line: None
    )
    # A user message queued mid-turn (AgentLoop.steer / inject_and_resume) has
    # just been logged, i.e. the model will see it on its next request.
    on_user_injected: Callable[[object], None] = field(default=lambda submission: None)
    # Pet notepad: persist unsaved editor text before read_notepad reads the file.
    # Returns True once flushed. None when no notepad editor exists (TUI, Telegram).
    on_flush_notepad: Callable[[], bool] | None = None
