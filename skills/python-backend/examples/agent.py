import logging
from abc import ABC, abstractmethod
from enum import Enum
from pydantic import BaseModel

# 7. Always use a logger
logger = logging.getLogger(__name__)

# 6. Always use Enums
class AgentRole(str, Enum):
    """Enumeration of available agent roles."""
    RESEARCHER = "researcher"
    WRITER = "writer"

class AgentConfig(BaseModel):
    """Pydantic model representing standard agent configuration."""
    role: AgentRole
    max_retries: int | None = 3  # 3. Modern type hinting

# 2. Abstract Base Classes with "Base" prefix
class BaseAgent(ABC):
    """Abstract base class defining the contract for all LangChain agents."""

    # 1. Class Organization: __init__ first
    def __init__(self, config: AgentConfig | None = None) -> None:
        """Initialize the agent with optional configuration."""
        self.config = config or AgentConfig(role=AgentRole.RESEARCHER)
        logger.info(f"Initialized BaseAgent with role: {self.config.role}")

    # 1. Class Organization: Public Static/Class Methods next
    @classmethod
    def create_default(cls) -> "BaseAgent":
        """Factory method to instantiate an agent with default settings."""
        return cls()

    # 1. Class Organization: Public Methods
    @abstractmethod
    def execute_task(self, prompt: str) -> str | None:
        """Execute the core LangGraph workflow."""
        pass

    # 1. Class Organization: Private Methods
    def _setup_langfuse_tracing(self) -> bool:
        """Initialize Langfuse monitoring callbacks."""
        logger.debug("Setting up Langfuse tracing.")
        return True

    # 1. Class Organization: Magic Methods last
    def __str__(self) -> str:
        """Return a string representation of the agent."""
        return f"Agent(role={self.config.role})"
