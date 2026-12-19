from langgraph.graph import END, START, StateGraph

from ai.camera import CameraSession
from ai.conversation_memory import ConversationMemory
from ai.prompt_builder import vision_requested
from ai.tts_engine import synthesize
from ai.whisper_engine import transcribe
from config.settings import Settings
from communication.mqtt_firmware import create_firmware
from workflow.nodes import make_nodes
from workflow.state import CocoState


def build_graph(client, settings: Settings, firmware=None, *, transcriber=transcribe, speaker=synthesize, camera=None, memory=None):
    firmware = firmware if firmware is not None else create_firmware(settings)
    camera = camera if camera is not None else CameraSession()
    memory = memory if memory is not None else ConversationMemory()
    graph = StateGraph(CocoState)
    for name, node in make_nodes(client, settings, firmware, transcriber, speaker, camera, memory).items():
        graph.add_node(name, node)

    def after_input(state):
        return "response" if state.get("error") else "context"

    def after_context(state):
        return "response" if state.get("error") else "router"

    def after_router(state):
        return "validator" if state.get("raw_content") else "llm"

    def after_llm(state):
        return "response" if state.get("error") else "validator"

    def after_validation(state):
        if state.get("error"):
            if state.get("recoverable") and state["attempts"] <= settings.retries:
                return "llm"
            return "response"
        return "audit"

    def after_audit(state):
        if state.get("error") or vision_requested(state["transcript"]):
            return "response"
        return "dispatch" if state["validated_output"]["commands"] else "response"

    graph.add_edge(START, "input")
    graph.add_conditional_edges("input", after_input, ["response", "context"])
    graph.add_conditional_edges("context", after_context, ["response", "router"])
    graph.add_conditional_edges("router", after_router, ["validator", "llm"])
    graph.add_conditional_edges("llm", after_llm, ["response", "validator"])
    graph.add_conditional_edges("validator", after_validation, ["response", "audit", "llm"])
    graph.add_conditional_edges("audit", after_audit, ["response", "dispatch"])
    graph.add_edge("dispatch", "response")
    graph.add_edge("response", "tts")
    graph.add_edge("tts", "memory")
    graph.add_edge("memory", END)
    return graph.compile()
