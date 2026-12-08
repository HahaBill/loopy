"""Research errors shared with the assistant before optional MCP tools are loaded."""


class ResearchToolError(RuntimeError):
    """An external tool could not finish its part of the run."""


class ResearchSetupRequired(ResearchToolError):
    """The requested operation could not start. No write has been submitted."""
