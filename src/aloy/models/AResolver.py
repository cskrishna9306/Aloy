# Import standard packages
from typing import Literal

# Import third-party packages
from pydantic import BaseModel, Field


class AResolver(BaseModel):
    """
    Models the resolver node's structured pick of the open TODO to cross off and the category file it lives in.
    """
    todo: str | None = Field(description="The matching open TODO's text exactly as written in the file, or the user's wording when category is none")
    category: Literal["Campaign.md", "Guild.md", "Expedition.md", "none"] = Field(description="The category file holding the matching TODO, or none if no single open TODO clearly matches")
