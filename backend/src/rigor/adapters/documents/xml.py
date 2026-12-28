from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from rigor.ports.extractor import ExtractionError, ExtractionFailure


def parse_xml(content: bytes) -> Element:
    """Rechaza cualquier DTD: con él vienen las entidades, internas o externas."""
    try:
        root: Element = fromstring(content, forbid_dtd=True)
    except (ParseError, DefusedXmlException, ValueError, LookupError):
        raise ExtractionError(ExtractionFailure.UNREADABLE) from None
    return root
