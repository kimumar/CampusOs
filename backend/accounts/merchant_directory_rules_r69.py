"""Public merchant directory rules, separate from paid campaign ranking."""
from .campaign_rules_r64 import text


def profile(description, location, contact, university, enabled):
    if type(enabled) is not bool or (university is not None and (type(university) is not int or university < 1)):
        raise ValueError('Invalid directory scope')
    return {'description':text(description,600),'location':text(location,200),
            'contact':text(contact,160),'university':university,'enabled':enabled}


def visible(entry, partner, revision, university_ids):
    return bool(entry and partner and entry.get('enabled') is True
                and entry.get('state') in (None,'approved')
                and partner.get('state')=='approved'
                and entry.get('partner_revision')==revision
                and (entry.get('university') is None or entry['university'] in university_ids))
