"""Versioned local API envelopes; row financial semantics remain owned by datasets."""
from typing import Optional,Literal,Any
from pydantic import BaseModel,ConfigDict,Field
from .configuration import Workspace
class Envelope(BaseModel):
 model_config=ConfigDict(extra='forbid')
 version:str
class DirectoryItem(BaseModel):
 instrument_id:str
 issuer_id:str
 code:str
 name:str
 exchange:str
 history_available:bool
 history_count:int
 close:Optional[str]
 volume:Optional[str]
 turnover:Optional[str]
 trade_date:Optional[str]
 status:str
class PreferenceResponse(BaseModel):
 revision:int
 workspace:Optional[Workspace]
class BootstrapResponse(Envelope):
 source:str
 quality:str
 synthetic:Literal[True]
 calendar:list[str]
 instruments:list[DirectoryItem]
 preferences:PreferenceResponse
 history_rows:int
 completeness:Literal['COMPLETE']
class BarsResponse(Envelope):
 source:str
 quality:str
 synthetic:Literal[True]
 as_of:str
 price_view:Literal['raw','adjusted']
 rows:list[dict[str,Any]]
 returned_count:int
 completeness:Literal['COMPLETE']
class QueryResponse(Envelope):
 rows:list[dict[str,Any]]
 returned_count:int
 completeness:Literal['COMPLETE']
class MasterResponse(Envelope):
 rows:list[dict[str,Any]]
 offset:int
 limit:int
 total_count:int
 returned_count:int
 has_more:bool
 completeness:Literal['COMPLETE','PARTIAL']
class CalendarResponse(Envelope):
 sessions:dict[str,list[list[str]]]
 previous:Optional[str]
 next:Optional[str]
