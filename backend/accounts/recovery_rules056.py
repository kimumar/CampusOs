"""Bounded read-only legacy recovery pages; no upload or deletion policy changes."""
import json

MAX_PAGE_BYTES = 512 * 1024
MAX_PAGE_ROWS = 40


def page_rows(candidates, *, max_bytes=MAX_PAGE_BYTES, max_rows=MAX_PAGE_ROWS):
    """Candidates are sorted (pk, serialized record) pairs, including lookahead.
    Never skip a record just because it exceeds the page budget.
    """
    rows=[]; size=0; last=None
    for pk, row in candidates:
        n=len(json.dumps(row, ensure_ascii=True, separators=(',', ':')).encode('ascii'))+1
        if n > max_bytes and not rows:
            raise ValueError('Individual legacy record exceeds recovery limit; assisted recovery required.')
        if len(rows)>=max_rows or size+n>max_bytes:
            return rows,last
        rows.append(row);size+=n;last=pk
    return rows,None


def legacy_record(kind,record_id,payload,deleted,modified_at):
    """Server-side deletion is authoritative even if a legacy payload disagrees.
    Return only a minimal marker for deleted content, never old note bodies.
    """
    if not isinstance(payload,dict):raise ValueError('Unreadable legacy record')
    tombstone=deleted is True or payload.get('is_deleted') is True or payload.get('deleted') is True
    if tombstone:
        payload={'id':record_id,'updated_at':modified_at.isoformat(),'is_deleted':True,'deleted':True}
        if kind=='recall_session':payload['session_id']=record_id
    return {'kind':kind,'id':record_id,'payload':payload,'deleted':tombstone}


def legacy_write_allowed(deleted,old_payload,new_deleted):
    """A legacy timestamp cannot authorize resurrection of a deleted record."""
    return new_deleted or not (deleted or old_payload.get('is_deleted') is True or old_payload.get('deleted') is True)


def legacy_conflict_free(existing_deleted, existing_payload, incoming_deleted, incoming_payload):
    """Legacy clients have no expected revision. Only exact replay is safe.
    A tombstone replay is safe even when old content has been minimized.
    """
    if not isinstance(existing_payload,dict) or not isinstance(incoming_payload,dict):return False
    old_deleted=existing_deleted is True or existing_payload.get('is_deleted') is True or existing_payload.get('deleted') is True
    if old_deleted or incoming_deleted:return old_deleted and incoming_deleted
    return json.dumps(existing_payload,sort_keys=True,separators=(',',':'),ensure_ascii=True)==json.dumps(incoming_payload,sort_keys=True,separators=(',',':'),ensure_ascii=True)

# User-owned original uploads MUST stay on the phone. Never accept binary
# documents or image/file fields inside the academic-record JSON envelope.
_FORBIDDEN_KEYS = ('image_bytes', 'image_data', 'pdf_bytes', 'pdf_data',
                   'file_bytes', 'file_data', 'attachment', 'attachments',
                   'base64', 'binary', 'file_path', 'image_path', 'pdf_path')

def contains_file_payload(value):
    if isinstance(value, dict):
        # Current My Documents envelopes and their source references are not
        # legacy cloud note/recall records. Reject even text-only derivatives.
        names={str(key).strip().lower() for key in value}
        if (names & {'documents','document_key','document_index','prepared_hash','ocr_results','original_document'}
                or {'bytes','pdf'} <= names or {'original','kind'} <= names
                or (value.get('source_kind') == 'material')
                or ('index' in value and isinstance(value['index'],dict) and {'chunks','text_hash'} <= set(value['index']))):
            return True
        for key, child in value.items():
            normalized = str(key).strip().lower()
            if any(part in normalized for part in _FORBIDDEN_KEYS):
                return True
            if contains_file_payload(child):
                return True
    elif isinstance(value, list):
        return any(contains_file_payload(child) for child in value)
    elif isinstance(value, str):
        if value.startswith(('data:image/', 'data:application/pdf;', '%PDF-')):
            return True
    return False

