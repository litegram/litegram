from __future__ import annotations

from typing import Annotated

from pydantic import Field

from .rich_block_anchor import RichBlockAnchor
from .rich_block_animation import RichBlockAnimation
from .rich_block_audio import RichBlockAudio
from .rich_block_block_quotation import RichBlockBlockQuotation
from .rich_block_buttons import RichBlockButtons
from .rich_block_collage import RichBlockCollage
from .rich_block_details import RichBlockDetails
from .rich_block_divider import RichBlockDivider
from .rich_block_document import RichBlockDocument
from .rich_block_expandable_block_quotation import RichBlockExpandableBlockQuotation
from .rich_block_footer import RichBlockFooter
from .rich_block_list import RichBlockList
from .rich_block_map import RichBlockMap
from .rich_block_mathematical_expression import RichBlockMathematicalExpression
from .rich_block_paragraph import RichBlockParagraph
from .rich_block_photo import RichBlockPhoto
from .rich_block_preformatted import RichBlockPreformatted
from .rich_block_pull_quotation import RichBlockPullQuotation
from .rich_block_section_heading import RichBlockSectionHeading
from .rich_block_slideshow import RichBlockSlideshow
from .rich_block_table import RichBlockTable
from .rich_block_thinking import RichBlockThinking
from .rich_block_video import RichBlockVideo
from .rich_block_voice_note import RichBlockVoiceNote

type RichBlockUnion = Annotated[
    RichBlockAnchor
    | RichBlockAnimation
    | RichBlockAudio
    | RichBlockBlockQuotation
    | RichBlockButtons
    | RichBlockCollage
    | RichBlockDetails
    | RichBlockDivider
    | RichBlockDocument
    | RichBlockExpandableBlockQuotation
    | RichBlockFooter
    | RichBlockList
    | RichBlockMap
    | RichBlockMathematicalExpression
    | RichBlockParagraph
    | RichBlockPhoto
    | RichBlockPreformatted
    | RichBlockPullQuotation
    | RichBlockSectionHeading
    | RichBlockSlideshow
    | RichBlockTable
    | RichBlockThinking
    | RichBlockVideo
    | RichBlockVoiceNote,
    Field(discriminator="type"),
]
