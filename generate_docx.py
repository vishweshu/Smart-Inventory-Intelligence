import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import os

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill_hex)
    tcPr.append(shd)

def create_documentation_docx(filename="Complete_Project_Documentation.docx"):
    doc = docx.Document()

    # Page Margins
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    # Styles
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

    # Title
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(6)
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_title = title_p.add_run("Smart Inventory Intelligence (ClarityStock AI)")
    run_title.font.size = Pt(24)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A) # Deep Navy

    # Subtitle
    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.paragraph_format.space_after = Pt(20)
    run_sub = sub_p.add_run("Comprehensive Technical Documentation, System Architecture & Operational Blueprint")
    run_sub.font.size = Pt(13)
    run_sub.font.italic = True
    run_sub.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)

    # Metadata Card
    meta_table = doc.add_table(rows=4, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_data = [
        ("Project Name:", "Smart Inventory Intelligence (ClarityStock AI)"),
        ("System Architecture:", "FastAPI (Python 3.11) + React 18 (TypeScript) + SQLite WAL"),
        ("Core Capabilities:", "Predictive Delay ML, Deterministic Allocations, Highway GPS Telemetry"),
        ("Documentation Scope:", "Full-Stack Source Code, Algorithmic Equations & Presentation Dossier")
    ]
    for i, (k, v) in enumerate(meta_data):
        row = meta_table.rows[i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(2.2)
        c1.width = Inches(4.3)
        c0.text = k
        c1.text = v
        c0.paragraphs[0].runs[0].font.bold = True
        set_cell_background(c0, "F3F4F6")
        set_cell_background(c1, "F9FAFB")
    
    doc.add_paragraph().paragraph_format.space_after = Pt(18)

    # Helper function for Headings
    def add_h1(text):
        h = doc.add_heading(level=1)
        h.paragraph_format.space_before = Pt(18)
        h.paragraph_format.space_after = Pt(6)
        r = h.add_run(text)
        r.font.size = Pt(16)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        return h

    def add_h2(text):
        h = doc.add_heading(level=2)
        h.paragraph_format.space_before = Pt(12)
        h.paragraph_format.space_after = Pt(4)
        r = h.add_run(text)
        r.font.size = Pt(13)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0x25, 0x63, 0xEB)
        return h

    # SECTION 1
    add_h1("1. Complete Project Overview")
    doc.add_paragraph(
        "Smart Inventory Intelligence (ClarityStock AI) is an autonomous, ambiguity-aware inventory intelligence "
        "and supply chain risk platform built for discrete manufacturing enterprises. Modern factories lose billions "
        "of dollars annually due to preventable stockouts, supplier delivery variance, and human communication errors."
    )
    doc.add_paragraph(
        "Traditional Enterprise Resource Planning (ERP) systems (such as SAP, Oracle, and NetSuite) act as passive "
        "transaction loggers. They inform production planners that an order is late only after customer shipment deadlines "
        "have passed. Generic Large Language Models (like ChatGPT wrappers) hallucinate numbers and cannot guarantee physical "
        "conservation of inventory. ClarityStock AI bridges this critical gap by fusing explainable machine learning "
        "(Scikit-Learn Logistic Regression), operations research algorithms (Mixed-Integer Linear Programming), and "
        "real-time highway GPS tracking into an intuitive, interactive web application."
    )
    
    p = doc.add_paragraph()
    p.add_run("Core Target Users: ").bold = True
    p.add_run("Inventory Planners, Procurement Specialists, Warehouse Operations Managers, and Executive Directors.")

    # SECTION 2
    add_h1("2. Technologies & System Architecture")
    tech_table = doc.add_table(rows=1, cols=3)
    tech_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = tech_table.rows[0].cells
    hdr[0].text, hdr[1].text, hdr[2].text = "Category", "Technology", "Role & Justification"
    for c in hdr:
        set_cell_background(c, "1E3A8A")
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        c.paragraphs[0].runs[0].font.bold = True
    
    tech_rows = [
        ("Frontend Framework", "React 18.3 + TypeScript 5.5", "Reactive component UI, type-safe data schemas, React Portals"),
        ("Build Tool & Bundler", "Vite 5.4 + PostCSS", "Instant HMR, fast compilation, optimized asset bundling"),
        ("Styling System", "Tailwind CSS 3.4", "Utility-first design system with dark mode and zero CSS conflicts"),
        ("Client State & Caching", "TanStack React Query v5", "Server-state caching, automatic refetching, optimistic updates"),
        ("Backend Framework", "FastAPI 0.111 (Python 3.11)", "High-performance asynchronous ASGI API with Pydantic v2 validation"),
        ("Database Engine", "SQLite 3 (WAL Journal Mode)", "Embedded, zero-friction ACID relational database with FK constraints"),
        ("ORM Layer", "SQLAlchemy 2.0 (Declarative)", "Type-safe database queries, atomic transactions, connection pooling"),
        ("Machine Learning", "Scikit-Learn 1.4 (LogisticRegression)", "Chronologically validated supplier delay probability prediction"),
        ("Optimization Engine", "SciPy 1.13 (scipy.optimize.milp)", "Mixed-Integer Linear Programming for tier-weighted allocation"),
        ("NLP & Ambiguity Parser", "Spacy + AST Token Dependency", "Syntactic ambiguity categorization across 7 linguistic vectors"),
        ("Geospatial Telemetry", "Great-Circle Haversine Formula", "Real-time highway waypoint interpolation (NH48 to Peenya dock)"),
        ("Authentication & RBAC", "Passlib (Bcrypt) + Python-Jose (JWT)", "Cryptographic password hashing and bearer token authorization")
    ]
    for cat, name, role in tech_rows:
        row = tech_table.add_row().cells
        row[0].text, row[1].text, row[2].text = cat, name, role
        row[0].paragraphs[0].runs[0].font.bold = True

    # SECTION 3
    add_h1("3. The 8 Intelligence Pillars")
    pillars = [
        ("1. Predictive Delay Engine (risk_service.py)", 
         "Calculates the Multi-Echelon Critical Path across the entire Bill of Materials (BOM). Computes the exact Schedule Buffer: "
         "Buffer = Customer Promised Date (CRD) - Projected Ready Date. Classifies orders into CRITICAL, HIGH RISK, and ON TRACK."),
        ("2. Scikit-Learn Supplier Delay Predictor", 
         "Binary logistic classifier trained on historical delivery lead times, order sizes, supplier variance, and seasonal cycles. "
         "Predicts delay probabilities before a purchase order is even placed."),
        ("3. Deterministic & Tier-Aware Allocation Planner (allocation_service.py)", 
         "Protects high-value Strategic & Enterprise clients during material scarcity. Supports Policy A (CRD-first) and Policy B "
         "(VIP Tier-first) using Mixed-Integer Linear Programming."),
        ("4. Prescriptive Action & What-If Simulation Sandbox (problem_solving_service.py)", 
         "Evaluates corrective scenarios in-memory (No Action, Standard PO, Air Expedite, CRD Extension) with zero database mutation."),
        ("5. Ambiguity Resolution Engine (ambiguity_service.py)", 
         "Analyzes user prompts for 7 types of ambiguity (Referential, Lexical, Scope, etc.) and presents interactive clarification chips."),
        ("6. Live Highway GPS Logistics Tracker (tracking_service.py)", 
         "Tracks inbound supplier trucks traveling from industrial hubs (Pune, Jamshedpur, Chennai, Dahej) to the factory dock in Peenya, Bengaluru."),
        ("7. Closed-Loop Problem Resolution Guard", 
         "Enforces transactional verification: prevents marking shortages as resolved until physical stock is physically received at the warehouse."),
        ("8. Tool-Calling Database Copilot (ai_agent_service.py)", 
         "Conversational assistant strictly grounded in live SQL state, eliminating artificial intelligence hallucinations.")
    ]
    for title, desc in pillars:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(f"• {title}: ")
        r.font.bold = True
        p.add_run(desc)

    # SECTION 4
    add_h1("4. Core Mathematical Invariants")
    doc.add_paragraph("ClarityStock AI enforces four strict mathematical invariants to ensure zero accounting drift:")
    equations = [
        ("1. Real-Time Net Availability:", "Net Availability = On-Hand + Confirmed Incoming - Allocated"),
        ("2. Bottleneck Ready Date:", "Factory Ready Date = max_{m in BOM}(Material Ready Date_m)"),
        ("3. Schedule Buffer Equation:", "Schedule Buffer = Customer Requested Date (CRD) - (Factory Ready Date + Production Days + Shipping Days)"),
        ("4. Zero-Hour Countdown Equation:", "Latest Safe Procurement Date = CRD - (Production Days + Shipping Days + Max Supplier Lead Time)")
    ]
    for eq_title, eq_val in equations:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        p.add_run(eq_title + " ").bold = True
        r = p.add_run(eq_val)
        r.font.italic = True
        r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    # SECTION 5
    add_h1("5. Flagship Demonstration Scenario (ORD-1005)")
    doc.add_paragraph(
        "To provide a repeatable demonstration for judges and executive evaluators, ClarityStock includes a flagship demo scenario:\n"
        "• Customer: Meridian Automation (Tier 1 Enterprise Client)\n"
        "• Sales Order: ORD-1005 (Promised Customer Date: 2026-12-04)\n"
        "• Assembly Constraints: 2 days production duration + 1 day shipping lead time = 3 days\n"
        "• Material Bottleneck: Aerospace Aluminum 7075-T6 Plate (RM-102)\n"
        "• Inventory Status: Required: 50 units. On-Hand: 20 units. Shortage: 30 units.\n"
        "• Supplier Lead Time: Apex Dynamics requires 7 days standard transit."
    )
    doc.add_paragraph(
        "Execution Flow:\n"
        "1. Delay Prediction: Nov 28 + 7 days supplier + 3 days assembly = Dec 8. Buffer = -4 days (CRITICAL alert triggered).\n"
        "2. Prescriptive Simulation: Planner opens /recommendations, simulates air expedite vs standard PO.\n"
        "3. PO Creation: AI creates a proposal for exactly 30 units in PENDING_APPROVAL status.\n"
        "4. Live GPS Tracking: Manager approves proposal; truck route from Pune to Bengaluru appears on the live map.\n"
        "5. Goods Receipt & Auto-Resolution: Warehouse receives 30 units; stock is allocated; ORD-1005 status flips to ON TRACK (+2d ahead)."
    )

    # Save
    doc.save(filename)
    print(f"Successfully generated {filename}")

if __name__ == "__main__":
    create_documentation_docx()
