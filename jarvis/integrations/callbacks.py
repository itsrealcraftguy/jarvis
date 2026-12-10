"""Persistente Rückruf-Erinnerungen und WhatsApp-Kontaktlinks."""
import asyncio
import datetime as dt
import re
import secrets

import dateparser
import httpx

from jarvis.core import notify, scheduler

PLAN = re.compile(r"(?:plane|plan|merk(?:e)?)\s+(?:einen?\s+|den\s+)?rückruf\s+(?:bei\s+|für\s+)?(.{1,100}?)\s+((?:heute|morgen|übermorgen|am|um|in|\d).+?)", re.I)


def command(text):
    text = text.strip().rstrip('.!?')
    lower = text.lower()
    if lower in {'rückrufe', 'geplante rückrufe', 'zeige meine rückrufe'}:
        return 'list', ()
    if match := re.fullmatch(r'rückruf löschen ([0-9a-f]{6})', lower):
        return 'cancel', match.groups()
    if match := PLAN.fullmatch(text):
        return 'plan', match.groups()
    if lower.startswith(('plane rückruf', 'plane einen rückruf', 'plan rückruf')):
        return 'example', ()
    match = re.fullmatch(r'whatsapp[- ]anruf(?:link)?\s+(?:(?:für|mit|an)\s+)?(.+)', text, re.I)
    if not match:
        match = re.fullmatch(r'ruf(?:e)?\s+(.+?)\s+(?:an\s+)?(?:auf|über|per) whatsapp(?:\s+an)?', text, re.I)
    if match:
        return 'link', match.groups()
    return None


def link(contact):
    from jarvis.integrations import phone_messages, whatsapp

    number = phone_messages.mobile_number(contact)
    label = contact
    explicit = re.sub(r'[ ()./-]', '', contact)
    if number:
        digits = '49' + number[1:]
    elif re.fullmatch(r'(?:\+|00)[1-9][0-9]{6,14}', explicit):
        digits = explicit.removeprefix('+').removeprefix('00')
    else:
        label, target = whatsapp.resolve_name(contact)
        if label is None:
            return target
        match = re.fullmatch(r'([1-9][0-9]{6,14})@s\.whatsapp\.net', target)
        if not match:
            return 'Gib mir für den WhatsApp-Anruf die Nummer im internationalen Format oder einen eindeutigen Kontakt.'
        digits = match[1]
    return f'Öffne den WhatsApp-Chat mit {label} und tippe auf den Hörer.\nhttps://wa.me/{digits}'


async def remind(contact, via_whatsapp):
    text = f'📞 Rückruf bei {contact} steht jetzt an.'
    if via_whatsapp:
        try:
            text += '\n' + await asyncio.to_thread(link, contact)
        except (OSError, httpx.HTTPError):
            pass
    await asyncio.to_thread(notify.text, text, urgent=True)


def handle(action, args):
    if action == 'link':
        return link(*args)
    if action == 'example':
        return 'Sag zum Beispiel: „Plane Rückruf bei Papa morgen um 18 Uhr per WhatsApp.“'
    if scheduler.sched is None:
        return 'Die Rückrufplanung startet gerade.'
    if action == 'list':
        entries = [job for job in scheduler.sched.get_jobs() if job.id.startswith('callback-')]
        return '\n'.join(f'{job.next_run_time.astimezone(scheduler.TZ):%d.%m.%Y %H:%M} · {job.args[0]} · {job.id[9:]}' for job in entries) or 'Sie haben keine geplanten Rückrufe.'
    if action == 'cancel':
        key = 'callback-' + args[0]
        if not scheduler.sched.get_job(key):
            return 'Den Rückruf finde ich nicht mehr.'
        scheduler.sched.remove_job(key)
        return 'Rückruf gelöscht.'
    contact, timing = args
    via_whatsapp = bool(re.search(r'\s+(?:per|über|auf) whatsapp$', timing, re.I))
    timing = re.sub(r'\s+(?:per|über|auf) whatsapp$', '', timing, flags=re.I)
    timing = re.sub(r'(\d{1,2})\s+uhr(?:\s+(\d{1,2}))?\b',
                    lambda m: f'{m[1]}:{int(m[2] or 0):02}', timing, flags=re.I)
    now = dt.datetime.now(scheduler.TZ)
    when = dateparser.parse(timing, languages=['de'], settings={
        'PREFER_DATES_FROM': 'future', 'RETURN_AS_TIMEZONE_AWARE': True,
        'TIMEZONE': 'Europe/Berlin', 'RELATIVE_BASE': now,
    })
    if not when or when <= now or not re.search(r'\d{1,2}:\d{2}|\bin\s+\d+\s+(?:minuten?|stunden?)', timing, re.I):
        return 'Wann genau? Sag zum Beispiel „Plane Rückruf bei Papa morgen um 18 Uhr“.'
    key = secrets.token_hex(3)
    scheduler.sched.add_job(remind, 'date', id='callback-' + key, run_date=when,
                            args=[contact, via_whatsapp], misfire_grace_time=3600)
    return f'Ich erinnere Sie am {when:%d.%m.%Y} um {when:%H:%M} an den Rückruf bei {contact}. Rückruf-Code: {key}.'
