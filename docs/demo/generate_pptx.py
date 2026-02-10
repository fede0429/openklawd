#!/usr/bin/env python3
"""
Generate a 5-slide PPTX for the OpenClawD pitch using python-pptx.
Run: pip install python-pptx && python docs/demo/generate_pptx.py
Outputs: docs/demo/OpenClawD_Pitch.pptx
"""
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

prs = Presentation()
prs.slide_width = Inches(13.33)
prs.slide_height = Inches(7.5)

# common styles
TITLE_FONT = 'Arial Black'
BODY_FONT = 'Calibri'

def add_slide(title, bullets):
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    title_tf = slide.shapes.title.text_frame
    title_tf.text = title
    title_tf.paragraphs[0].font.name = TITLE_FONT
    title_tf.paragraphs[0].font.size = Pt(40)
    body = slide.shapes.placeholders[1].text_frame
    body.clear()
    for i, b in enumerate(bullets):
        p = body.add_paragraph() if i>0 else body.paragraphs[0]
        p.text = b
        p.level = 0
        p.font.name = BODY_FONT
        p.font.size = Pt(24)

# Slide 1
add_slide('Enterprises Can\'t Trust Their Agents', [
    'API keys leak and scripts run with excessive privileges',
    'No consistent auditing, cross-agent escalation risk',
    'Result: data exposure, compliance failures, costly incidents'
])

# Slide 2
add_slide('OpenClawD Architecture', [
    'Control Plane (Gatekeeper, Policy Engine, Orchestrator)',
    'Runtime Plane (Sandboxed Adapters, Model Proxy)',
    'Design: session isolation, signed agent contracts, policy-first'
])

# Slide 3
add_slide('Ephemeral Authorization', [
    'Short-lived tokens scoped to session + resource patterns',
    'Replay protection (Redis) and fine-grained permissions',
    'Enforces least-privilege automatically at runtime'
])

# Slide 4
add_slide('Sandbox & Audit', [
    'gVisor/WASM isolation; network egress via controlled proxy',
    'Prompt hardening + human approval hooks for high-risk actions',
    'Append-only signed audit trail for compliance and forensics'
])

# Slide 5
add_slide('Business Value & Roadmap', [
    'MVP: secure tool authorization, session tokens, sandboxed execution',
    'Next: SI integrations, human approval workflows, tenant isolation',
    'Pilot offer: PoC in 2–4 weeks with your critical flow'
])

out = 'docs/demo/OpenClawD_Pitch.pptx'
prs.save(out)
print('Wrote', out)
