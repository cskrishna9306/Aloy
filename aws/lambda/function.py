# Import standard packages
from xml.sax.saxutils import escape

# Import Alexa Skills Kit SDK
from ask_sdk_core.dispatch_components import AbstractRequestHandler, AbstractExceptionHandler
from ask_sdk_core.skill_builder import SkillBuilder
from ask_sdk_core.utils import get_slot_value, is_intent_name, is_request_type
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_model import Response

# Import custom modules
from src.aloy import Aloy

# Instantiate once per warm Lambda container, not per invocation
# This avoids rebuilding the Bedrock client/re-reading the persona file every call
aloy = Aloy()


def joanna(text: str) -> str:
    """
    Wraps text in SSML for the Polly Joanna voice in the conversational style.
    escape() stops &, < and > in the LLM output from breaking the SSML.
    """
    return f'<voice name="Joanna"><amazon:domain name="conversational">{escape(text)}</amazon:domain></voice>'


class SummarizeTodosHandler(AbstractRequestHandler):
    """
    Handles "Alexa, open my aloy" and "Alexa, ask my aloy what's on my plate" by sending them straight to the summarizer.
    """

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return (
            is_request_type("LaunchRequest")(handler_input)
            or is_intent_name("SummarizeTodosIntent")(handler_input)
        )

    def handle(self, handler_input: HandlerInput) -> Response:
        # Alexa already decided this is a briefing, so skip the router
        summary = aloy.run(route="summarizer")

        # run() swallows its own errors and returns "", so hand off to the exception handler
        if not summary:
            raise RuntimeError("Aloy failed to summarize the TODOs")

        return (
            handler_input.response_builder
            .speak(joanna(summary))
            .set_should_end_session(True)
            .response
        )


class AddTodoIntentHandler(AbstractRequestHandler):
    """
    Handles "Alexa, ask Aloy to add <todo>" by sending the TODO straight to the writer.
    """

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AddTodoIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        todo = get_slot_value(handler_input, "todo")

        # Alexa matched the intent but didn't catch the TODO itself, so ask again
        if not todo:
            prompt = "What should I add? Say add, then the TODO."
            return (
                handler_input.response_builder
                .speak(joanna(prompt))
                .ask(joanna(prompt))
                .response
            )

        # Alexa already decided this is a TODO to add, so skip the router
        reply = aloy.run(input=f"Add this to my TODO list: {todo}", route="writer")

        # run() swallows its own errors and returns "", so hand off to the exception handler
        if not reply:
            raise RuntimeError(f"Aloy failed to log the TODO: {todo}")

        return (
            handler_input.response_builder
            .speak(joanna(reply))
            .set_should_end_session(True)
            .response
        )

class ResolveTodoIntentHandler(AbstractRequestHandler):
    """
    Handles "Alexa, ask Aloy to remove <todo>" by sending the TODO straight to the resolver.
    """

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("ResolveTodoIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        todo = get_slot_value(handler_input, "todo")

        # Alexa matched the intent but didn't catch the TODO itself, so ask again
        if not todo:
            prompt = "What should I remove? Say remove, then the TODO."
            return (
                handler_input.response_builder
                .speak(joanna(prompt))
                .ask(joanna(prompt))
                .response
            )

        # Alexa already decided this is a TODO to remove, so skip the router
        reply = aloy.run(input=f"Resolve this from my TODO list: {todo}", route="resolver")

        # run() swallows its own errors and returns "", so hand off to the exception handler
        if not reply:
            raise RuntimeError(f"Aloy failed to resolve the TODO: {todo}")

        return (
            handler_input.response_builder
            .speak(joanna(reply))
            .set_should_end_session(True)
            .response
        )

class CatchAllExceptionHandler(AbstractExceptionHandler):
    """
    Fallback so a Bedrock/GH failure doesn't just hang Alexa.
    """

    def can_handle(self, handler_input: HandlerInput, exception: Exception) -> bool:
        return True

    def handle(self, handler_input: HandlerInput, exception: Exception) -> Response:
        # Log the real error so it shows up in CloudWatch, since Alexa only hears the generic reply
        print(f"Error: Alexa request failed - {exception}")

        return (
            handler_input.response_builder
            .speak("Something went wrong with your TODOs. Try again shortly.")
            .set_should_end_session(True)
            .response
        )


# Instantiate the Alexa SkillBuilder
sb = SkillBuilder()
sb.add_request_handler(SummarizeTodosHandler())
sb.add_request_handler(AddTodoIntentHandler())
sb.add_request_handler(ResolveTodoIntentHandler())
sb.add_exception_handler(CatchAllExceptionHandler())

handler = sb.lambda_handler()
