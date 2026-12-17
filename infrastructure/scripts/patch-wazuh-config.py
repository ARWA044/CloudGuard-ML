#!/usr/bin/env python3
"""Minimal, validated edits to Wazuh 4.x manager XML and Filebeat YAML.

Usage: python patch-wazuh-config.py manager SOURCE OUTPUT
       python patch-wazuh-config.py filebeat SOURCE OUTPUT
"""
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

LOCATION = "/var/log/cloudguard/minio-audit.jsonl"

def parse_manager_blocks(text):
    """Wazuh ossec.conf is an XML *fragment* with multiple ossec_config roots."""
    if re.search(r'<\?xml\b', text, flags=re.I):
        raise ValueError('XML declarations not supported in Wazuh config fragment')
    try:
        wrapper = ET.fromstring('<cloudguard_config_root>\n' + text + '\n</cloudguard_config_root>')
    except ET.ParseError as exc:
        raise ValueError(f'Invalid Wazuh configuration: {exc}') from exc
    if not wrapper.findall('ossec_config'):
        raise ValueError('No <ossec_config> sections found')
    if any(child.tag != 'ossec_config' for child in wrapper):
        raise ValueError('Unexpected top-level element outside <ossec_config>')
    return wrapper


def patch_manager(text):
    wrapper = parse_manager_blocks(text)
    sections = wrapper.findall('ossec_config')
    tags = wrapper.findall('./ossec_config/global/logall_json')
    if len(tags) != 1:
        raise ValueError(f'Expected exactly one global/logall_json, got {len(tags)}')
    if (tags[0].text or '').strip() not in ('yes', 'no'):
        raise ValueError('Unexpected logall_json value')

    locations = [node for section in sections for node in section.findall('localfile')
                 if (node.findtext('location') or '').strip() == LOCATION]
    if len(locations) > 1:
        raise ValueError('Duplicate MinIO localfile entries; please fix manually')
    if locations and (locations[0].findtext('log_format') or '').strip() != 'json':
        raise ValueError('Existing MinIO localfile is not JSON; please fix manually')

    updated, n = re.subn(r'(<logall_json>\s*)(?:yes|no)(\s*</logall_json>)',
                         r'\g<1>yes\g<2>', text)
    if n != 1:
        raise ValueError(f'Expected one logall_json replacement, got {n}')

    if not locations:
        block = ('\n  <!-- CloudGuard ML: sanitized MinIO audit events only -->\n'
                 '  <localfile>\n'
                 '    <log_format>json</log_format>\n'
                 f'    <location>{LOCATION}</location>\n'
                 '  </localfile>\n')
        # Insert into the section that owns logall_json, which is unambiguous.
        match = re.search(r'<ossec_config\b[^>]*>.*?<global\b[^>]*>.*?<logall_json>',
                          updated, flags=re.S)
        if match is None:
            raise ValueError('Could not locate global block in config text')
        close = updated.find('</ossec_config>', match.start())
        if close < 0:
            raise ValueError('Missing closing ossec_config')
        updated = updated[:close] + block + updated[close:]

    verified = parse_manager_blocks(updated)
    valid_tags = verified.findall('./ossec_config/global/logall_json')
    if len(valid_tags) != 1 or (valid_tags[0].text or '').strip() != 'yes':
        raise ValueError('JSON archive setting was not applied')
    valid_locations = [node for section in verified.findall('ossec_config')
                       for node in section.findall('localfile')
                       if (node.findtext('location') or '').strip() == LOCATION
                       and (node.findtext('log_format') or '').strip() == 'json']
    if len(valid_locations) != 1:
        raise ValueError('MinIO JSON monitor not installed exactly once')
    return updated

def patch_filebeat(text):
    # Match only the archives stanza in the Wazuh filebeat module. Do not edit alerts.
    # Structure: filebeat.modules: ... module: wazuh ... archives: ... enabled: false
    match = re.search(r'(?m)^(?P<indent>[ \t]*)archives:\s*(?:#.*)?$', text)
    if not match:
        raise ValueError('Filebeat archives: section not found')
    if len(re.findall(r'(?m)^[ \t]*archives:\s*(?:#.*)?$', text)) != 1:
        raise ValueError('Multiple archives: sections; refusing ambiguous update')
    tail = text[match.end():]
    indent = len(match.group('indent'))
    # Stop when reaching equal or lesser indentation non-comment YAML key.
    region_end = len(tail)
    for m in re.finditer(r'(?m)^([ \t]*)([^\s#][^\n]*):(?:\s|$)', tail):
        if len(m.group(1)) <= indent:
            region_end = m.start()
            break
    region = tail[:region_end]
    pattern = r'(?m)^([ \t]+enabled:\s*)(?:true|false)(\s*(?:#.*)?)$'
    if len(re.findall(pattern, region)) != 1:
        raise ValueError('Expected one archives.enabled setting')
    patched, n = re.subn(pattern, r'\g<1>true\g<2>', region)
    assert n == 1
    return text[:match.end()] + patched + tail[region_end:]

def main():
    if len(sys.argv) != 4 or sys.argv[1] not in {'manager','filebeat'}:
        raise SystemExit('Usage: patch-wazuh-config.py {manager|filebeat} INPUT OUTPUT')
    mode, source, dest = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    original = source.read_text(encoding='utf-8')
    updated = patch_manager(original) if mode == 'manager' else patch_filebeat(original)
    dest.write_text(updated, encoding='utf-8')
    print(f'[OK] {mode}: validated configuration, changed={updated != original}')

if __name__ == '__main__':
    main()
