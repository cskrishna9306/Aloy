# Import standard packages
from typing import Any, Literal

# Import Langchain packages
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.state import CompiledStateGraph

# Import custom modules
from src.aloy.config import config
from src.aloy.models import AState, AWriter, ARoute, ASummary, AResolver
from src.aloy.tools import fetch_todos, update_todos, resolve_todos
from src.aloy.utils import get_llm, jev_route, load_system_prompt


class Aloy:
    """
    Python object housing the main design of Aloy.
    """

    def __init__(self):
        """
        Initialize Aloy.
        """

        # Aloy follows a router -> {summarizer, writer} design
        # The router decides whether the user wants a TODO briefing or wants to log a new TODO
        # The writer also determines which TODO category the new TODO belongs to

        # Load all the relevant system prompts for the sub-agents
        self.system_prompt: str = load_system_prompt("PERSONA.md") or ""
        self.router_instructions: str = load_system_prompt("Router.md") or ""
        self.summarizer_instructions: str = load_system_prompt("Summarizer.md") or ""
        self.writer_instructions: str = load_system_prompt("Writer.md") or ""
        self.resolver_instructions: str = load_system_prompt("Resolver.md") or ""

        # Initialize the LLMs
        # The router and writer classify/extract, so they stay at a low temperature for consistency
        # The summarizer speaks in Aloy's voice, so it runs warmer to keep the persona from flattening out
        self.low_temp_llm = get_llm(temperature=0.2)
        self.high_temp_llm = get_llm(temperature=0.7)

        # Instantiate the router, summarizer, and writer w/ their respective output classes
        self.router_llm = self.low_temp_llm.with_structured_output(ARoute)
        self.summarizer_llm = self.high_temp_llm.with_structured_output(ASummary)
        self.writer_llm = self.low_temp_llm.with_structured_output(AWriter)
        self.resolver_llm = self.low_temp_llm.with_structured_output(AResolver)

        # Create the state graph
        self._workflow = self.create_workflow()

        return

    def router(self, state: AState) -> dict[str, Any]:
        """
        Router node responsible for determining if we need to invoke the summarizer or the writer sub-agents.

        Args:
            state (AState): The input state

        Returns:
            dict[str, Any]: The dictionary to update in the graph's global state
        """
        # Route w/ Jev when enabled, falling back to Claude Haiku if Jev fails
        if config.JEV_ENABLED:
            try:
                result: ARoute = jev_route(state.input)
                return {"route": result.route}

            except Exception as e:
                print(f"Error: Jev failed to route, falling back to Claude Haiku - {e}")

        # Call the router to classify the user's intent
        result: ARoute = self.route_with_haiku(state.input)

        return {"route": result.route}

    def route_with_haiku(self, input: str) -> ARoute:
        """
        Classify the user's intent w/ Claude Haiku. Shared by the router node and the routing evals.

        Args:
            input (str): The input from the user

        Returns:
            ARoute: The router's decision on which sub-agent to invoke next
        """
        return self.router_llm.invoke(
            [
                SystemMessage(content=self.system_prompt),
                SystemMessage(content=self.router_instructions),
                HumanMessage(content=input),
            ]
        )

    def summarizer(self, state: AState) -> dict[str, Any]:
        """
        Summarizer node responsible for fetching my TODOs and summarizing them.

        Args:
            state (AState): The input state

        Returns:
            dict[str, Any]: The dictionary to update in the graph's global state
        """
        # Fetch my current TODOs from GH
        todos = fetch_todos(config.GH_TODO_REPO_PATHS)
        todos_blob = "\n\n".join(f"### {path}\n{content}" for path, content in todos.items())

        # Call the summarizer to draft the spoken briefing
        result: ASummary = self.summarizer_llm.invoke(
            [
                SystemMessage(content=self.system_prompt),
                SystemMessage(content=self.summarizer_instructions),
                HumanMessage(content=todos_blob),
            ]
        )

        return {"response": result.response}

    def writer(self, state: AState) -> dict[str, Any]:
        """
        Writer node responsible for rephrasing and updating the TODOs in the GH repo.

        Args:
            state (AState): The input state

        Returns:
            dict[str, Any]: The dictionary to update in the graph's global state
        """
        # Call the writer to rephrase the TODO and pick its target category
        extraction: AWriter = self.writer_llm.invoke(
            [
                SystemMessage(content=self.system_prompt),
                SystemMessage(content=self.writer_instructions),
                HumanMessage(content=state.input),
            ]
        )

        # Push the rephrased TODO to the bottom of the chosen category file in GH
        update_todos(todo=extraction.todo, todo_category=extraction.category)

        return {"response": f"Got it. I've added \"{extraction.todo}\" to your {extraction.category} list."}
    
    def resolver(self, state: AState) -> dict[str, Any]:
        """
        Resolver node responsible for crossing off a finished TODO in the GH repo.

        Args:
            state (AState): The input state

        Returns:
            dict[str, Any]: The dictionary to update in the graph's global state
        """
        try:
            # Only open TODOs can be crossed off, so the trimmed view is exactly what the resolver should pick from
            todos = fetch_todos(config.GH_TODO_REPO_PATHS)
            todos_blob = "\n\n".join(f"### {path}\n{content}" for path, content in todos.items())

            # Call the resolver to pick the open TODO the user means and the file it lives in
            extraction: AResolver = self.resolver_llm.invoke(
                [
                    SystemMessage(content=self.system_prompt),
                    SystemMessage(content=self.resolver_instructions),
                    SystemMessage(content=todos_blob),
                    HumanMessage(content=state.input),
                ]
            )

            # The model found no single clear match (nothing fits, or several fit equally), so don't touch any file
            # Unlike the writer, there isn't always a valid category: the TODO has to already exist somewhere
            if extraction.category == "none" or not extraction.todo:
                return {"response": f"I couldn't find a single TODO matching \"{extraction.todo or state.input}\" on your lists."}

            # Cross off that one line in code and push it to GH as a PR
            resolve_todos(todo=extraction.todo, todo_category=extraction.category)

            return {"response": f"Got it. I've crossed off \"{extraction.todo}\" on your {extraction.category} list."}

        except Exception as e:
            # Catch any exceptions
            print(f"Error: Ran into an error while resolving the TODO - {e}")

        return {}

    def create_workflow(self) -> CompiledStateGraph:
        """
        Routine responsible for creating the LangGraph state graph w/ the router, summarizer, and writer sub-agents.

        Architecture:
        - Aloy follows a router -> {summarizer, writer} design
        - The router decides whether the user wants a TODO briefing or wants to log a new TODO
        - The summarizer fetches and reads back a spoken summary of the outstanding TODOs
        - The writer rephrases the new TODO, picks its category, and pushes it to GH
        - The resolver picks the open TODO the user means, crosses it off, and pushes it to GH
        """
        # Initialize the graph (no nodes yet)
        graph = StateGraph(AState)

        # Add the router, summarizer, and writer nodes
        graph.add_node("router", self.router)
        graph.add_node("summarizer", self.summarizer)
        graph.add_node("writer", self.writer)
        graph.add_node("resolver", self.resolver)

        # Define the flow
        # First, the entry point
        # A caller that already knows the route (e.g. an Alexa intent) skips the router entirely
        graph.add_conditional_edges(
            START,
            lambda state: state.route or "router",
            {
                "router"    : "router",
                "summarizer": "summarizer",
                "writer"    : "writer",
                "resolver"  : "resolver",
            },
        )

        # Next, the conditional edges based on the router's decision
        graph.add_conditional_edges(
            "router",
            lambda state: state.route,
            {
                "summarizer": "summarizer",
                "writer"    : "writer",
                "resolver"  : "resolver",
            },
        )

        # All of summarizer, writer, and resolver are terminal for now
        graph.add_edge("summarizer", END)
        graph.add_edge("writer", END)
        graph.add_edge("resolver", END)

        # Finally, compile the graph itself
        workflow = graph.compile()

        return workflow

    def run(
        self,
        input: str = "Give me a summary of my current TODOs.",
        route: Literal["summarizer", "writer", "resolver"] | None = None,
    ) -> str:
        """
        Runs the entire Aloy architecture.

        Args:
            input (str): The provided input that drives the sub-agent flow
            route (Literal["summarizer", "writer", "resolver"] | None): Sub-agent to run directly, skipping the router. None routes w/ the router.

        Returns:
            str: The final response string generated by Aloy
        """
        try:
            # Execute the workflow
            result = self._workflow.invoke({"input": input, "route": route})

            # Validate the presence of a final response
            response = result.get("response")
            if not response:
                raise ValueError("Aloy failed to generate a response!")

            return response

        except Exception as e:
            # Catch any misc exceptions
            print(f"Error: Ran into an error while running Aloy - {e}")

        return ""
