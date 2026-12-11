from typing_extensions import override
from comfy_api.latest import ComfyExtension, io

from .minimax_h3_refs import NODES
from .minimax_h3_dialogue_merger import MinimaxH3DialogueMerger
from .simple_nodes import SIMPLE_NODES
from .keyframe_nodes import KEYFRAME_NODES


class MinimaxH3Extension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [*NODES, MinimaxH3DialogueMerger, *SIMPLE_NODES, *KEYFRAME_NODES]


async def comfy_entrypoint() -> MinimaxH3Extension:
    return MinimaxH3Extension()
