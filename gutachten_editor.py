#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gutachten-Editor
================

Projektbasierte Oberfläche zum Erstellen von Gutachten, Terminsberichten,
Stellungnahmen und Einladungen zum Vor-Ort-Termin.

Konzept
--------
- **Projekt** (eine XML-Datei): Gutachtenstamm-Nummer (z. B. `G-2612xxxx`)
  plus Projekt-Stammdaten (Auftraggeber, Auftragnehmer, Einsatzort,
  Gutachter, Auftragsdatum) und eine **Textbaustein-Bibliothek**.
- **Dokumente**: beliebig viele pro Projekt. Jedes Dokument hat einen Typ
  (Gutachten / Terminsbericht / Stellungnahme / Einladung zum Vor-Ort-Termin)
  und eine zweistellige Ziffer (01, 02, ...), die mitgedruckt wird:
  `G-2612xxxx-01`. Alle Dokumente gehören zum selben Gutachten, unterscheiden
  sich aber in der Verwendung.
- **Kapitelhierarchie**: Kapitel (Überpunkte) mit Unterkapiteln (1.1, 1.2, ...),
  automatische Nummerierung.
- **Absätze als Blöcke**: jeder Absatz ist ein eigener Block mit Abstand;
  Verschieben per **Drag & Drop** am Griff (kein Hoch-/Runterklicken).
- **Mini-Formatierung** je Absatz: fett / kursiv / unterstrichen (LaTeX-Markup),
  **Variablen** `{{auftraggeber}}` usw. per Menü, **Abbildungsverweise** per
  Auswahlliste, **Textbausteine** aus der Bibliothek per Menü.
- **Speichern als XML** (hierarchisch, jederzeit wieder öffnen; alte Einzeldatei-
  Gutachten werden beim Öffnen automatisch in ein Projekt umgewandelt).
- **Ausgabe als LaTeX**, direkt **PDF-kompilierbar** aus der App.

Betriebssystemfrei: reines Python 3 (nur Standardbibliothek / tkinter) auf
Linux, Windows und macOS.

Voraussetzungen
---------------
- Python 3.8+ mit tkinter
  * Windows/macOS: im Python-Installer enthalten
  * Linux: Paket `python3-tk` nachinstallieren, falls fehlend
- Für die PDF-Erzeugung zusätzlich eine TeX-Distribution
  (`pdflatex` oder `xelatex` im PATH): TeX Live (Linux), MiKTeX (Windows),
  MacTeX (macOS). Fehlt sie, liefert der Editor die `.tex`-Datei.

Start
-----
    python3 gutachten_editor.py

Bedienung (Kurzform)
--------------------
- Links oben: Dokumentenliste des Projekts. ＋ Dokument legt über den Typ-
  Dialog ein neues Dokument an; die Ziffer (01, 02, ...) wird automatisch
  vergeben. Projekt-Stammdaten und Textbausteine unter »Datei«.
- Links unten: Kapitelbaum des ausgewählten Dokuments (Kapitel / Unterkapitel
  anlegen, umbenennen, löschen).
- Rechts: Absätze des ausgewählten Kapitels. Am linken Rand (⠿) mit der Maus
  anfassen und bei gedrückter Taste an die Zielposition ziehen; die grüne
  Linie zeigt die Einfügeposition.
- Mini-Werkzeugleiste je Absatz: F = fett, K = kursiv, U = unterstrichen,
  Var ▾ = Variable einfügen, Abb ▾ = Abbildungsverweis, Baustein ▾ =
  Textbaustein einfügen, ✕ = Absatz löschen.
- Abbildungen (Datei → Abbildungen, je Dokument): Bilddatei + Bildunterschrift.
  Verweise `Abbildung~\\ref{fig:N}` werden im PDF zu »Abbildung 3« aufgelöst;
  die Bilder erscheinen automatisch im Anhang.
- Speichern: Datei → Speichern (Ctrl+S) als XML.
- Ausgabe: Datei → LaTeX exportieren / PDF kompilieren (jeweils für das
  ausgewählte Dokument).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

APP_NAME = "Gutachten-Editor"

# Farbwelt (Design)
F_HINTERGRUND = "#eceef2"     # Fensterhintergrund
F_SEITENLEISTE = "#fafbfc"    # linke Spalte
F_KARTE = "#ffffff"           # Absatz-Karten
F_KARTE_KOPF = "#f2f4f7"      # Karten-Kopfzeile
F_KARTE_RAND = "#dfe3ea"      # Karten-Rahmen
F_AKZENT = "#2f6fed"          # Akzentfarbe (Auswahl, Drag-Indikator)
F_AKZENT_HELL = "#e8effd"     # Akzent hell (Hover, Auswahl-Hintergrund)
F_TEXT = "#22262e"
F_GRAU = "#8a9099"

DOKUMENT_TYPEN = [
    "Gutachten",
    "Terminsbericht",
    "Stellungnahme",
    "Einladung zum Vor-Ort-Termin",
]

# Projekt-Stammdaten (= Variablen, projektweit gültig)
PROJEKT_STAMMDATEN = [
    ("gutachter", "Sachverständiger"),
    ("auftraggeber_name", "Auftraggeber (Name)"),
    ("auftraggeber_anschrift", "Auftraggeber (Anschrift)"),
    ("auftragnehmer_name", "Auftragnehmer (Name)"),
    ("auftragnehmer_anschrift", "Auftragnehmer (Anschrift)"),
    ("einsatzort", "Einsatzort / Besichtigungsobjekt"),
    ("auftragsdatum", "Auftragsdatum"),
]

ABB_EINFUEGEN = "Abbildung~\\ref{fig:%d}"

FESTTEXT_SCHLUSSERKLAERUNG = (
    "Dieses Gutachten ist nur mit Unterschrift (auch digital) des "
    "Sachverständigen gültig. Es darf ohne schriftliche Genehmigung des "
    "Sachverständigen nicht vervielfältigt werden und ist im Bedarfsfall beim "
    "Sachverständigen anzufordern. Die dem Sachverständigen überlassenen "
    "Unterlagen werden in Kopie im Büro des Sachverständigen archiviert. Die "
    "Aufbewahrungsfrist beträgt 10 Jahre. Der Sachverständige versichert, dass "
    "er die Stellungnahme unparteiisch und nach bestem Fach- und Sachwissen "
    "erstattet hat. Jegliche persönliche Haftung des Sachverständigen wird, "
    "soweit gesetzlich zulässig, ausgeschlossen. Eventuelle Ansprüche können "
    "nur gegen die Vermögensschadensversicherung des Sachverständigen "
    "vorgebracht werden. Der Sachverständige bestätigt mit seiner "
    "Unterschrift, dass ihm keine der Ablehnungsgründe entgegenstehen, "
    "derentwegen jemand als Sachverständiger unzulässig wäre oder dessen "
    "Aussagen keine Glaubwürdigkeit beigemessen werden kann. Der "
    "Sachverständige erklärt, dass er den Bericht ohne die Mitwirkung Dritter "
    "erstellt hat.\n\n"
    "_______________________________ [Datum]\n"
    "{{gutachter}}\n\n"
    "© Urheberschutz, alle Rechte vorbehalten. Dieser Bericht ist nur für den "
    "Auftraggeber und den angegebenen Zweck bestimmt. Die Verwendung über den "
    "angegebenen Zweck hinaus, Vervielfältigung oder Veröffentlichung, gleich "
    "welcher Art, auch von Auflistungen, Berechnungen oder sonstigen "
    "Einzelheiten ist, außer bei gesetzlicher Auskunftspflicht, nur mit "
    "schriftlicher Genehmigung durch den Verfasser gestattet und ist "
    "zusätzlich zu honorieren. Eine Vervielfältigung, Verwendung oder "
    "Verwertung durch Dritte ist ebenfalls nur mit schriftlicher Genehmigung "
    "gestattet."
)


# --------------------------------------------------------------------------
# Datenmodell
# --------------------------------------------------------------------------

@dataclass
class Absatz:
    text: str = ""


@dataclass
class Kapitel:
    titel: str = ""
    kinder: list = field(default_factory=list)   # Absatz- oder Kapitel-Knoten


@dataclass
class Abbildung:
    nr: int
    pfad: str = ""
    unterschrift: str = ""


@dataclass
class Textbaustein:
    name: str
    text: str = ""


@dataclass
class Dokument:
    typ: str = DOKUMENT_TYPEN[0]
    nummer: int = 1                      # zweistellige Ziffer, z. B. 1 -> "01"
    titel: str = ""
    erstellungsdatum: str = ""
    abbildungen: list = field(default_factory=list)
    kapitel: list = field(default_factory=list)

    def naechste_abbildungsnummer(self):
        belegt = {a.nr for a in self.abbildungen}
        n = 1
        while n in belegt:
            n += 1
        return n


@dataclass
class Projekt:
    stamm: str = "G-YYMMxxxx"            # Gutachtenstamm-Nummer
    stammdaten: dict = field(default_factory=dict)
    textbausteine: list = field(default_factory=list)
    dokumente: list = field(default_factory=list)

    def naechste_dokumentnummer(self):
        belegt = {d.nummer for d in self.dokumente}
        n = 1
        while n in belegt:
            n += 1
        return n

    def volle_nummer(self, dok):
        return "%s-%02d" % (self.stamm, dok.nummer)


# --------------------------------------------------------------------------
# Vorlagen
# --------------------------------------------------------------------------

def _k(titel, *kinder):
    return Kapitel(titel, list(kinder))


def dokumentstruktur(typ):
    """Kapitelvorlage je Dokumenttyp."""
    a = Absatz
    if typ == "Gutachten":
        return [
            _k("Allgemeine Angaben",
               Kapitel("Vorbemerkungen", [a(
                   "Der Auftraggeber beauftragte den Sachverständigen mit der "
                   "zerstörungsfrei auszuführenden Untersuchung des genannten "
                   "Objekts und der Erstellung eines darauf bezogenen "
                   "Gutachtens.")])),
            _k("Auftrag",
               Kapitel("Auftragsbeschreibung"),
               Kapitel("Zweck der Untersuchung"),
               Kapitel("Fragestellungen"),
               Kapitel("Vorgeschichte"),
               Kapitel("Abgrenzung")),
            _k("Vor-Ort-Termine",
               Kapitel("Ortstermin vom TT.MM.JJJJ")),
            _k("Bewertung der Ist-Situation"),
            _k("Beantwortung der Fragestellungen"),
            _k("Schlusserklärung", Absatz(FESTTEXT_SCHLUSSERKLAERUNG)),
        ]
    if typ == "Terminsbericht":
        return [
            _k("Vor-Ort-Termine",
               Kapitel("Ortstermin vom TT.MM.JJJJ")),
            _k("Feststellungen"),
            _k("Bewertung der Feststellungen"),
        ]
    if typ == "Stellungnahme":
        return [
            _k("Anlass"),
            _k("Fragestellungen"),
            _k("Bewertung"),
            _k("Schlusserklärung", Absatz(FESTTEXT_SCHLUSSERKLAERUNG)),
        ]
    if typ == "Einladung zum Vor-Ort-Termin":
        return [
            _k("Anlass", Absatz(
                "Auftraggeber ist {{auftraggeber_name}}, "
                "{{auftraggeber_anschrift}}. Betroffen ist das Objekt "
                "{{einsatzort}}.")),
            _k("Termin", Absatz(
                "Der Vor-Ort-Termin findet am TT.MM.JJJJ um TT:TT Uhr am "
                "Einsatzort statt. Bitte bringen Sie etwaige Schlüssel für "
                "die betroffenen Bauteile mit.")),
            _k("Hinweise"),
        ]
    return []


def default_titel(typ):
    if typ == "Gutachten":
        return "Gutachten über [Gegenstand], {{einsatzort}}"
    if typ == "Terminsbericht":
        return "Terminsbericht zum Objekt {{einsatzort}}"
    if typ == "Stellungnahme":
        return "Stellungnahme zum Objekt {{einsatzort}}"
    if typ == "Einladung zum Vor-Ort-Termin":
        return "Einladung zum Vor-Ort-Termin, Objekt {{einsatzort}}"
    return typ


def textbaustein_vorlage():
    return [
        Textbaustein(
            "Anlass (Versicherungsbeauftragung)",
            "Am TT.MM.JJJJ nahm [Name] (Schadensachbearbeitung, "
            "[Versicherer]) telefonisch mit dem Sachverständigen Kontakt auf "
            "und schilderte den Schadenfall. Nach kurzer Darstellung des "
            "Schadenhergangs erklärte sich der Sachverständige bereit, die "
            "Begutachtung zu übernehmen. Im Zuge der Beauftragung übersandte "
            "die Versicherung die erforderlichen Schadendaten und "
            "Unterlagen. Auftraggeber ist {{auftraggeber_name}}, "
            "{{auftraggeber_anschrift}}."),
        Textbaustein(
            "Vorbemerkungen (zerstörungsfrei)",
            "Der Auftraggeber beauftragte den Sachverständigen mit der "
            "zerstörungsfrei auszuführenden Untersuchung des genannten "
            "Objekts und der Erstellung eines darauf bezogenen Gutachtens."),
        Textbaustein(
            "Schlusserklärung (Festtext)",
            FESTTEXT_SCHLUSSERKLAERUNG),
    ]


def vorlage_projekt():
    projekt = Projekt()
    projekt.stammdaten = {
        "gutachter": "Christian Achenbach-Reiche",
        "auftraggeber_name": "",
        "auftraggeber_anschrift": "",
        "auftragnehmer_name": "",
        "auftragnehmer_anschrift": "",
        "einsatzort": "",
        "auftragsdatum": "",
    }
    projekt.textbausteine = textbaustein_vorlage()
    dok = Dokument(typ="Gutachten", nummer=1,
                   titel=default_titel("Gutachten"))
    dok.kapitel = dokumentstruktur("Gutachten")
    projekt.dokumente = [dok]
    return projekt


# --------------------------------------------------------------------------
# XML
# --------------------------------------------------------------------------

def kapitel_to_xml(kap, parent):
    e = ET.SubElement(parent, "kapitel")
    e.set("titel", kap.titel)
    for kind in kap.kinder:
        if isinstance(kind, Absatz):
            ET.SubElement(e, "absatz").text = kind.text
        else:
            kapitel_to_xml(kind, e)


def kapitel_from_xml(e):
    kap = Kapitel(e.get("titel", ""))
    for kind in e:
        if kind.tag == "absatz":
            kap.kinder.append(Absatz(kind.text or ""))
        elif kind.tag == "kapitel":
            kap.kinder.append(kapitel_from_xml(kind))
    return kap


def projekt_to_xml(projekt):
    root = ET.Element("projekt")
    root.set("version", "2")
    root.set("stamm", projekt.stamm)
    st = ET.SubElement(root, "stammdaten")
    for k, _anzeige in PROJEKT_STAMMDATEN:
        ET.SubElement(st, "eintrag").set("name", k)
        st[-1].set("wert", projekt.stammdaten.get(k, ""))
    tb = ET.SubElement(root, "textbausteine")
    for b in projekt.textbausteine:
        e = ET.SubElement(tb, "baustein")
        e.set("name", b.name)
        e.text = b.text
    doks = ET.SubElement(root, "dokumente")
    for dok in projekt.dokumente:
        e = ET.SubElement(doks, "dokument")
        e.set("typ", dok.typ)
        e.set("nummer", str(dok.nummer))
        e.set("titel", dok.titel)
        e.set("erstellungsdatum", dok.erstellungsdatum)
        abbs = ET.SubElement(e, "abbildungen")
        for a in dok.abbildungen:
            x = ET.SubElement(abbs, "abbildung")
            x.set("nr", str(a.nr))
            x.set("pfad", a.pfad)
            x.text = a.unterschrift
        inhalt = ET.SubElement(e, "inhalt")
        for k in dok.kapitel:
            kapitel_to_xml(k, inhalt)
    try:
        ET.indent(root)
    except AttributeError:
        pass
    return ET.ElementTree(root)


def projekt_from_xml(pfad):
    tree = ET.parse(pfad)
    root = tree.getroot()
    if root.tag == "gutachten":
        return _legacy_lesen(root)     # altes Einzeldokument-Format
    projekt = Projekt(stamm=root.get("stamm", "G-YYMMxxxx"))
    st = root.find("stammdaten")
    if st is not None:
        for e in st.findall("eintrag"):
            projekt.stammdaten[e.get("name", "")] = e.get("wert", "")
    tb = root.find("textbausteine")
    if tb is not None:
        for e in tb.findall("baustein"):
            projekt.textbausteine.append(
                Textbaustein(e.get("name", ""), (e.text or "")))
    doks = root.find("dokumente")
    if doks is not None:
        for e in doks.findall("dokument"):
            dok = Dokument(typ=e.get("typ", DOKUMENT_TYPEN[0]),
                           nummer=int(e.get("nummer", "0")),
                           titel=e.get("titel", ""),
                           erstellungsdatum=e.get("erstellungsdatum", ""))
            abbs = e.find("abbildungen")
            if abbs is not None:
                for x in abbs.findall("abbildung"):
                    dok.abbildungen.append(Abbildung(
                        nr=int(x.get("nr", "0")),
                        pfad=x.get("pfad", ""),
                        unterschrift=(x.text or "").strip()))
            inhalt = e.find("inhalt")
            if inhalt is not None:
                for x in inhalt.findall("kapitel"):
                    dok.kapitel.append(kapitel_from_xml(x))
            projekt.dokumente.append(dok)
    return projekt


def _legacy_lesen(root):
    """Wandelt das alte Einzeldokument-Format (<gutachten>) in ein Projekt."""
    projekt = vorlage_projekt()
    projekt.textbausteine = []
    meta = root.find("metadaten")
    dok = projekt.dokumente[0]
    if meta is not None:
        alt = {k: meta.get(k, "") for k in
               ("titel", "auftragsnummer", "auftraggeber", "besichtigungsort",
                "auftragsdatum", "erstellungsdatum")}
        projekt.stamm = alt["auftragsnummer"] or projekt.stamm
        dok.titel = alt["titel"] or dok.titel
        projekt.stammdaten["auftraggeber_name"] = alt["auftraggeber"]
        projekt.stammdaten["einsatzort"] = alt["besichtigungsort"]
        projekt.stammdaten["auftragsdatum"] = alt["auftragsdatum"]
        dok.erstellungsdatum = alt["erstellungsdatum"]
    dok.kapitel = []
    inhalt = root.find("inhalt")
    if inhalt is not None:
        for e in inhalt.findall("kapitel"):
            dok.kapitel.append(kapitel_from_xml(e))
    abbs = root.find("abbildungen")
    if abbs is not None:
        for x in abbs.findall("abbildung"):
            dok.abbildungen.append(Abbildung(
                nr=int(x.get("nr", "0")),
                pfad=x.get("pfad", ""),
                unterschrift=(x.text or "").strip()))
    return projekt


# --------------------------------------------------------------------------
# LaTeX
# --------------------------------------------------------------------------

def tex_escape(s):
    """Maskiert Strukturtext (Titel, Bildunterschriften, Metadaten)."""
    for c in "&%$#_{}":
        s = s.replace(c, "\\" + c)
    return s.replace("~", r"\textasciitilde{}").replace("^", r"\textasciicircum{}")


def absatz_latex(t):
    """Absatztext enthält ggf. LaTeX-Markup (\\textbf{...} etc.), das bleibt
    erhalten; nur die übrigen Sonderzeichen werden maskiert."""
    for c in "&%#_":
        t = t.replace(c, "\\" + c)
    return t


SECTION_BEFEHLE = ("section", "subsection", "subsubsection", "subsubsection")


def variablen_werte(projekt, dok):
    """Alle auflösbaren Variablen für ein Dokument."""
    werte = {}
    for k, _anzeige in PROJEKT_STAMMDATEN:
        werte[k] = projekt.stammdaten.get(k, "")
    werte["auftragsnummer"] = projekt.volle_nummer(dok)
    werte["gutachtenstamm"] = projekt.stamm
    werte["typ"] = dok.typ
    werte["titel"] = dok.titel
    werte["datum"] = dok.erstellungsdatum
    return werte


def resolve(text, werte):
    for k, v in werte.items():
        text = text.replace("{{%s}}" % k, v)
    return text


def latex_deckblatt(projekt, dok, werte):
    v = [
        r"\thispagestyle{empty}",
        r"\begin{center}",
        r"{\LARGE\bfseries " + tex_escape(resolve(dok.titel, werte)) + r"}\\[2ex]",
        r"{\large " + tex_escape(dok.typ) + r"}\\[1ex]",
        r"Auftragsnummer: " + tex_escape(werte["auftragsnummer"]),
        r"\end{center}",
        "",
        r"\vspace{2ex}",
    ]
    # Blöcke Auftraggeber / Auftragnehmer (leere Blöcke werden unterdrückt)
    auftraggeber = [werte.get("auftraggeber_name", "").strip(),
                    werte.get("auftraggeber_anschrift", "").strip()]
    auftragnehmer = [werte.get("auftragnehmer_name", "").strip(),
                      werte.get("auftragnehmer_anschrift", "").strip()]
    ag = [z for z in auftraggeber if z]
    an = [z for z in auftragnehmer if z]
    if ag or an:
        v.append(r"\noindent")
        if ag:
            v.append(r"\begin{minipage}[t]{%s\textwidth}" %
                     ("0.48" if an else "1.0"))
            v.append(r"\textbf{Auftraggeber}\\")
            v.append(tex_escape(" \\\\ ".join(ag)))
            v.append(r"\end{minipage}")
        if an:
            v.append(r"\hfill" if ag else "")
            v.append(r"\begin{minipage}[t]{%s\textwidth}" %
                     ("0.48" if ag else "1.0"))
            v.append(r"\textbf{Auftragnehmer}\\")
            v.append(tex_escape(" \\\\ ".join(an)))
            v.append(r"\end{minipage}")
        v.append("")
        v.append(r"\vspace{2ex}")
        v.append("")
    v += [
        r"\begin{tabular}{@{}p{5.5cm}p{10cm}@{}}",
    ]
    zeilen = [("Einsatzort", werte.get("einsatzort", "")),
              ("Auftragsdatum", werte.get("auftragsdatum", "")),
              ("Erstellungsdatum", dok.erstellungsdatum),
              ("Sachverständiger", werte.get("gutachter", "")),
              ("Ausfertigungen",
               "1. Auftraggeber, 2. Sachverständiger")]
    for anzeige, wert in zeilen:
        if wert:
            v.append(r"\textbf{%s:} & %s \\" % (tex_escape(anzeige),
                                               tex_escape(wert)))
    v += [
        r"\end{tabular}",
        "",
        r"\clearpage",
        "% ---- Inhaltsverzeichnis ----",
        r"\tableofcontents",
        r"\clearpage",
    ]
    return v


def latex_source(projekt, dok, bildpfade=None):
    """Erzeugt den kompletten LaTeX-Quelltext für ein Dokument.
    bildpfade: Optional dict Originalpfad -> flacher Dateiname (für die
    PDF-Kompilierung in einem temporären Verzeichnis)."""
    werte = variablen_werte(projekt, dok)
    v = [
        r"\documentclass[11pt,a4paper]{article}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage[ngerman]{babel}",
        r"\usepackage[margin=2.5cm]{geometry}",
        r"\usepackage{graphicx}",
        r"\usepackage{caption}",
        r"\usepackage{parskip}",
        r"\setlength{\parindent}{0pt}",
        "",
        r"\begin{document}",
        "",
        "% ---- Deckblatt ----",
    ]
    v += latex_deckblatt(projekt, dok, werte)

    def walk(kap, tiefe, out):
        befehl = SECTION_BEFEHLE[min(tiefe, len(SECTION_BEFEHLE) - 1)]
        out.append("")
        out.append("\\" + befehl + "{" +
                   tex_escape(resolve(kap.titel, werte)) + "}")
        for kind in kap.kinder:
            if isinstance(kind, Absatz):
                if kind.text.strip():
                    out.append("")
                    out.append(absatz_latex(resolve(kind.text, werte)))
            else:
                walk(kind, tiefe + 1, out)

    for kap in dok.kapitel:
        walk(kap, 0, v)

    if dok.abbildungen:
        v += ["", r"\clearpage", r"\section*{Anlagen}",
              r"\addcontentsline{toc}{section}{Anlagen}"]
        for a in sorted(dok.abbildungen, key=lambda x: x.nr):
            pfad = bildpfade.get(a.pfad, a.pfad) if bildpfade else a.pfad
            v += [
                "",
                r"\setcounter{figure}{%d}" % (a.nr - 1),
                r"\begin{center}",
                r"\includegraphics[width=0.85\textwidth]{%s}" % pfad,
                r"\end{center}",
                r"\captionof{figure}{%s}" % tex_escape(resolve(
                    a.unterschrift, werte)),
                r"\label{fig:%d}" % a.nr,
                r"\medskip",
            ]

    v += ["", r"\end{document}"]
    return "\n".join(v) + "\n"


# --------------------------------------------------------------------------
# Oberfläche
# --------------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1300x830")
        self._stil_einrichten()
        self.projekt = vorlage_projekt()
        self.datei = None
        self.knoten = {}             # Treeview-iid -> Kapitel
        self.dok_iids = {}           # iid -> Dokument
        self.aktuelles_dok = None
        self.aktuell = None          # ausgewähltes Kapitel
        self.zeilen = []             # sichtbare Zeilen rechts
        self.drag_karte = None

        self._menue_anlegen()
        self._aufbau_anlegen()
        self.dokumente_aktualisieren()
        if self.projekt.dokumente:
            self.dokument_waehlen(self.projekt.dokumente[0])
        self.bind("<Control-s>", lambda e: self.speichern())

    # ---------------- Menü ----------------

    def _menue_anlegen(self):
        m = tk.Menu(self)
        dm = tk.Menu(m, tearoff=0)
        dm.add_command(label="Neu (Projekt-Vorlage)", command=self.neu_aus_vorlage)
        dm.add_command(label="Öffnen …", accelerator="Ctrl+O", command=self.oeffnen)
        dm.add_separator()
        dm.add_command(label="Speichern", accelerator="Ctrl+S", command=self.speichern)
        dm.add_command(label="Speichern unter …", command=lambda: self.speichern(unter=True))
        dm.add_separator()
        dm.add_command(label="Projekt-Stammdaten …", command=self.stammdaten_dialog)
        dm.add_command(label="Textbausteine …", command=self.baustein_dialog)
        dm.add_command(label="Abbildungen (Dokument) …", command=self.abbildungen_dialog)
        dm.add_separator()
        dm.add_command(label="LaTeX exportieren …", command=self.latex_exportieren)
        dm.add_command(label="LaTeX-Vorschau", command=self.latex_vorschau)
        dm.add_command(label="PDF kompilieren …", command=self.pdf_kompilieren)
        dm.add_separator()
        dm.add_command(label="Beenden", command=self.destroy)
        m.add_cascade(label="Datei", menu=dm)

        km = tk.Menu(m, tearoff=0)
        km.add_command(label="Neues Dokument …", command=self.neues_dokument)
        km.add_command(label="Dokument löschen", command=self.dokument_loeschen)
        km.add_separator()
        km.add_command(label="Neues Kapitel", command=self.neues_kapitel)
        km.add_command(label="Neues Unterkapitel", command=self.neues_unterkapitel)
        km.add_separator()
        km.add_command(label="Kapitel umbenennen", command=self.kapitel_umbenennen)
        km.add_command(label="Kapitel löschen", command=self.kapitel_loeschen)
        m.add_cascade(label="Struktur", menu=km)

        hm = tk.Menu(m, tearoff=0)
        hm.add_command(label="Kurzanleitung", command=self.hilfe_anzeigen)
        m.add_cascade(label="Hilfe", menu=hm)

        self.config(menu=m)

    # ---------------- Design ----------------

    def _schriftfamilie(self):
        try:
            familien = set(tkfont.families())
        except Exception:
            return "Helvetica"
        for f in ("Segoe UI", "SF Pro Text", "Ubuntu", "Cantarell",
                  "DejaVu Sans", "Helvetica Neue", "Helvetica"):
            if f in familien:
                return f
        return "Helvetica"

    def _stil_einrichten(self):
        fam = self._schriftfamilie()
        self.f_fam = fam
        self.f_basis = (fam, 10)
        self.f_klein = (fam, 9)
        self.f_fett = (fam, 9, "bold")
        self.f_titel = (fam, 12, "bold")
        style = ttk.Style(self)
        for thema in ("clam", "alt"):
            try:
                style.theme_use(thema)
                break
            except tk.TclError:
                continue
        style.configure(".", background=F_HINTERGRUND, foreground=F_TEXT,
                         font=self.f_basis)
        style.configure("TFrame", background=F_HINTERGRUND)
        style.configure("TLabel", background=F_HINTERGRUND, foreground=F_TEXT)
        style.configure("Seite.TFrame", background=F_SEITENLEISTE)
        style.configure("Seite.TLabel", background=F_SEITENLEISTE,
                        foreground=F_TEXT)
        style.configure("TButton", background="#ffffff", relief="flat",
                        borderwidth=0, focusthickness=0, padding=(10, 5),
                        font=self.f_klein, foreground=F_TEXT)
        style.map("TButton",
                  background=[("active", F_AKZENT_HELL)],
                  foreground=[("active", F_AKZENT)])
        style.configure("TEntry", fieldbackground="#ffffff")
        style.configure("Treeview", background="#ffffff",
                        fieldbackground="#ffffff", borderwidth=0,
                        rowheight=28, font=self.f_basis)
        style.configure("Treeview.Heading", background=F_KARTE_KOPF,
                        foreground=F_GRAU, font=self.f_fett, relief="flat")
        style.map("Treeview",
                  background=[("selected", F_AKZENT_HELL)],
                  foreground=[("selected", F_TEXT)])
        style.configure("TScrollbar", background=F_HINTERGRUND,
                        troughcolor=F_HINTERGRUND, borderwidth=0)
        self.option_add("*Menu.font", self.f_klein)
        # Basis-Schriften: wirkt auch auf Dialoge und einfache tk-Widgets
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont",
                     "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=fam, size=10)
            except tk.TclError:
                pass

    # ---------------- Aufbau ----------------

    def _aufbau_anlegen(self):
        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True)

        links = ttk.Frame(paned, width=360, style="Seite.TFrame")
        paned.add(links, weight=1)

        # --- Projekt / Dokumente ---
        kopf = ttk.Frame(links, style="Seite.TFrame")
        kopf.pack(fill="x", padx=8, pady=(8, 2))
        ttk.Label(kopf, text="Projekt", font=self.f_fett,
                  style="Seite.TLabel").pack(side="left")
        ttk.Button(kopf, text="Stammdaten …", width=12,
                   command=self.stammdaten_dialog).pack(side="right")
        self.stamm_label = ttk.Label(links, text="", font=self.f_klein,
                                     style="Seite.TLabel")
        self.stamm_label.pack(anchor="w", padx=10)

        ttk.Label(links, text="Dokumente", font=self.f_fett,
                  style="Seite.TLabel").pack(anchor="w", padx=8, pady=(6, 2))
        self.doktree = ttk.Treeview(links, selectmode="browse", height=4,
                                    show="tree")
        self.doktree.pack(fill="x", padx=8)
        self.doktree.bind("<<TreeviewSelect>>", self._dok_auswahl)
        dbf = ttk.Frame(links)
        dbf.pack(fill="x", padx=8, pady=(4, 6))
        for text, cmd in [("＋ Dokument", self.neues_dokument),
                          ("Löschen", self.dokument_loeschen),
                          ("Textbausteine …", self.baustein_dialog)]:
            ttk.Button(dbf, text=text, command=cmd).pack(side="left",
                                                         padx=(0, 4))

        ttk.Separator(links).pack(fill="x", padx=8, pady=2)

        # --- Kapitelbaum ---
        ttk.Label(links, text="Kapitelstruktur", font=self.f_fett,
                  style="Seite.TLabel").pack(anchor="w", padx=8, pady=(6, 2))
        self.tree = ttk.Treeview(links, selectmode="browse")
        self.tree.pack(fill="both", expand=True, padx=8, pady=4)
        self.tree.bind("<<TreeviewSelect>>", self._baum_auswahl)

        bf = ttk.Frame(links)
        bf.pack(fill="x", padx=8, pady=(0, 8))
        for text, cmd in [
                ("＋ Kapitel", self.neues_kapitel),
                ("＋ Unterkapitel", self.neues_unterkapitel),
                ("Umbenennen", self.kapitel_umbenennen),
                ("Löschen", self.kapitel_loeschen)]:
            ttk.Button(bf, text=text, command=cmd).pack(side="left", padx=(0, 4))

        # --- rechts: Absätze ---
        rechts = ttk.Frame(paned)
        paned.add(rechts, weight=3)

        rkopf = ttk.Frame(rechts)
        rkopf.pack(fill="x", padx=10, pady=(10, 4))
        self.kapitel_label = ttk.Label(rkopf, text="", font=self.f_titel)
        self.kapitel_label.pack(side="left")
        ttk.Button(rkopf, text="＋ Absatz",
                   command=self.neuer_absatz).pack(side="right")

        self.canvas = tk.Canvas(rechts, bg=F_HINTERGRUND, highlightthickness=0)
        sb = ttk.Scrollbar(rechts, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.canvas.bind("<Configure>", lambda e: self._layout())
        for seq in ("<Button-4>", "<Button-5>", "<MouseWheel>"):
            self.bind_all(seq, self._rad_all)

        self.status = tk.Label(self, text="Bereit", anchor="w",
                               bg=F_KARTE_KOPF, fg=F_GRAU,
                               padx=10, pady=4, font=self.f_klein)
        self.status.pack(fill="x", side="bottom")

    # ---------------- Dokumente ----------------

    def dokumente_aktualisieren(self, ausgewaehlt=None):
        self.doktree.delete(*self.doktree.get_children())
        self.dok_iids = {}
        self.stamm_label.config(text="Gutachtenstamm: %s" % self.projekt.stamm)
        for dok in self.projekt.dokumente:
            iid = self.doktree.insert(
                "", "end",
                text="%s-%02d   %s" % (self.projekt.stamm, dok.nummer, dok.typ))
            self.dok_iids[iid] = dok
            if ausgewaehlt is dok:
                self.doktree.selection_set(iid)
                self.doktree.see(iid)

    def _dok_auswahl(self, _event=None):
        sel = self.doktree.selection()
        if sel and sel[0] in self.dok_iids:
            self.dokument_waehlen(self.dok_iids[sel[0]])

    def _baum_auswahl(self, _event=None):
        kap = self.gewaehltes_kapitel()
        if kap:
            self.kapitel_anzeigen(kap)

    def dokument_waehlen(self, dok):
        self.aktuelles_dok = dok
        self.knoten = {}
        self.tree.delete(*self.tree.get_children())
        self._status()

        def add(kap, parent, praefix):
            iid = self.tree.insert(parent, "end", open=True,
                                   text="%s  %s" % (praefix, kap.titel))
            self.knoten[iid] = kap
            nr = 0
            for kind in kap.kinder:
                if isinstance(kind, Kapitel):
                    nr += 1
                    add(kind, iid, praefix + "." + str(nr))
            return iid

        for i, kap in enumerate(dok.kapitel, 1):
            iid = add(kap, "", str(i))
            if i == 1:
                self.tree.selection_set(iid)
                self.tree.see(iid)
        if dok.kapitel:
            self.kapitel_anzeigen(dok.kapitel[0])
        else:
            self.aktuell = None
            self.kapitel_label.config(text="(keine Kapitel)")
            for w in self.canvas.find_all():
                self.canvas.delete(w)
            self.zeilen = []

    def neues_dokument(self):
        dlg = tk.Toplevel(self)
        dlg.title("Neues Dokument")
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)
        nr = self.projekt.naechste_dokumentnummer()
        tk.Label(dlg, text="Dokumenttyp:").grid(row=0, column=0,
                                               sticky="w", padx=10, pady=6)
        typ_var = tk.StringVar(value=DOKUMENT_TYPEN[0])
        cb = ttk.Combobox(dlg, textvariable=typ_var, state="readonly",
                          values=DOKUMENT_TYPEN, width=28)
        cb.grid(row=0, column=1, padx=10, pady=6)
        tk.Label(dlg, text="Titel:").grid(row=1, column=0, sticky="w",
                                          padx=10, pady=6)
        titel_var = tk.StringVar(value=default_titel(DOKUMENT_TYPEN[0]))
        te = tk.Entry(dlg, textvariable=titel_var, width=40)
        te.grid(row=1, column=1, padx=10, pady=6)
        nummer_label = tk.Label(dlg, text="", fg="#555")
        nummer_label.grid(row=2, column=0, columnspan=2, sticky="w",
                          padx=10, pady=2)

        def nummer_aktualisieren(*_):
            nummer_label.config(
                text="Nummer: %s-%02d" % (self.projekt.stamm, nr))
        def typ_geaendert(*_):
            titel_var.set(default_titel(typ_var.get()))
        typ_var.trace_add("write", typ_geaendert)
        nummer_aktualisieren()

        def anlegen():
            typ = typ_var.get()
            dok = Dokument(typ=typ, nummer=nr, titel=titel_var.get().strip())
            dok.kapitel = dokumentstruktur(typ)
            self.projekt.dokumente.append(dok)
            dlg.destroy()
            self.dokumente_aktualisieren(dok)
            self.dokument_waehlen(dok)
        ttk.Button(dlg, text="Anlegen", command=anlegen).grid(
            row=3, column=0, columnspan=2, pady=10)
        dlg.bind("<Return>", lambda e: anlegen())

    def dokument_loeschen(self):
        dok = self.aktuelles_dok
        if not dok:
            return
        if len(self.projekt.dokumente) <= 1:
            messagebox.showinfo(APP_NAME, "Das letzte Dokument des Projekts "
                                "kann nicht gelöscht werden.")
            return
        if not messagebox.askyesno(
                APP_NAME, "Dokument %s-%02d (%s) löschen?" %
                (self.projekt.stamm, dok.nummer, dok.typ)):
            return
        self.projekt.dokumente.remove(dok)
        self.dokumente_aktualisieren()
        self.dokument_waehlen(self.projekt.dokumente[0])

    # ---------------- Kapitel-Aktionen ----------------

    def neu_aus_vorlage(self):
        if not messagebox.askyesno(APP_NAME, "Aktuelles Projekt verwerfen und "
                                   "Projekt-Vorlage (Gutachten + "
                                   "Textbausteine) laden?"):
            return
        self.projekt = vorlage_projekt()
        self.datei = None
        self._status()
        self.dokumente_aktualisieren()
        self.dokument_waehlen(self.projekt.dokumente[0])

    def _aktuelles_kapitel_verzeichnis(self):
        return self.aktuelles_dok.kapitel if self.aktuelles_dok else []

    def neues_kapitel(self):
        if not self.aktuelles_dok:
            messagebox.showinfo(APP_NAME, "Bitte zuerst ein Dokument anlegen.")
            return
        titel = simpledialog.askstring(APP_NAME, "Titel des neuen Kapitels:")
        if not titel:
            return
        kap = Kapitel(titel)
        self.aktuelles_dok.kapitel.append(kap)
        self.dokument_waehlen(self.aktuelles_dok)
        self.tree.selection_set(self._iid_von(kap))

    def neues_unterkapitel(self):
        vater = self.gewaehltes_kapitel()
        if not vater:
            messagebox.showinfo(APP_NAME, "Bitte zuerst ein Kapitel auswählen.")
            return
        titel = simpledialog.askstring(APP_NAME, "Titel des neuen Unterkapitels:")
        if not titel:
            return
        kap = Kapitel(titel)
        vater.kinder.append(kap)
        self.dokument_waehlen(self.aktuelles_dok)
        self.tree.selection_set(self._iid_von(kap))

    def kapitel_umbenennen(self):
        kap = self.gewaehltes_kapitel()
        if not kap:
            return
        titel = simpledialog.askstring(APP_NAME, "Neuer Titel:",
                                       initialvalue=kap.titel)
        if titel:
            kap.titel = titel
            self.dokument_waehlen(self.aktuelles_dok)
            self.tree.selection_set(self._iid_von(kap))

    def kapitel_loeschen(self):
        kap = self.gewaehltes_kapitel()
        if not kap:
            return
        if not messagebox.askyesno(APP_NAME, "Kapitel »%s« samt Inhalt "
                                   "löschen?" % kap.titel):
            return

        def entferne(liste, ziel):
            for kind in liste:
                if kind is ziel:
                    liste.remove(kind)
                    return True
                if isinstance(kind, Kapitel) and entferne(kind.kinder, ziel):
                    return True
            return False

        kapitel_liste = self._aktuelles_kapitel_verzeichnis()
        if kap in kapitel_liste:
            kapitel_liste.remove(kap)
        else:
            for k in kapitel_liste:
                if entferne(k.kinder, kap):
                    break
        self.dokument_waehlen(self.aktuelles_dok)

    def gewaehltes_kapitel(self):
        sel = self.tree.selection()
        if sel and sel[0] in self.knoten:
            return self.knoten[sel[0]]
        return None

    def _iid_von(self, ziel):
        for iid, kap in self.knoten.items():
            if kap is ziel:
                return iid
        return ""

    def _praefix_von(self, ziel):
        """Nummernpfad, z. B. '3.2.1', für ein Kapitel bestimmen."""
        def suche(kap, pfad):
            if kap is ziel:
                return pfad
            nr = 0
            for kind in kap.kinder:
                if isinstance(kind, Kapitel):
                    nr += 1
                    erg = suche(kind, pfad + "." + str(nr))
                    if erg:
                        return erg
            return None

        for i, kap in enumerate(self._aktuelles_kapitel_verzeichnis(), 1):
            erg = suche(kap, str(i))
            if erg:
                return erg
        return ""

    # ---------------- Absätze (Karten) ----------------

    def kapitel_anzeigen(self, kap):
        self.aktuell = kap
        self._sync_absaetze()
        for w in self.canvas.find_all():
            self.canvas.delete(w)
        self.zeilen = []
        self.drag_karte = None
        praefix = self._praefix_von(kap)
        self.kapitel_label.config(text="%s  %s" % (praefix, kap.titel))

        nr = 0
        for kind in kap.kinder:
            if isinstance(kind, Absatz):
                self.zeilen.append({"art": "card", "absatz": kind,
                                    "karte": self._karte_erzeugen(kind)})
            else:
                nr += 1
                text = "→ Unterkapitel %s.%d: %s (links im Baum auswählen)" % (
                    praefix, nr, kind.titel)
                lbl = tk.Label(self.canvas, text=text, anchor="w",
                               fg=F_GRAU, bg=F_HINTERGRUND,
                               font=(self.f_fam, 9, "italic"))
                self.zeilen.append({"art": "label", "win": lbl})
        self._layout()
        self.canvas.yview_moveto(0)

    def _karte_erzeugen(self, absatz):
        c = self.canvas
        frame = tk.Frame(c, bg=F_KARTE, bd=0, highlightthickness=1,
                         highlightbackground=F_KARTE_RAND)
        kopf = tk.Frame(frame, bg=F_KARTE_KOPF)
        kopf.pack(fill="x")
        grip = tk.Label(kopf, text="⠿", bg=F_KARTE_KOPF, fg=F_GRAU,
                        padx=8, cursor="fleur", font=(self.f_fam, 12))
        grip.pack(side="left")
        tk.Label(kopf, text="Absatz", bg=F_KARTE_KOPF, fg=F_GRAU,
                 font=(self.f_fam, 8)).pack(side="left", padx=(2, 8))

        text = tk.Text(frame, height=4, wrap="word", bd=0,
                      highlightthickness=1, highlightbackground=F_KARTE_RAND,
                      padx=10, pady=7, font=self.f_basis)
        text.pack(fill="both", expand=True)
        text.insert("1.0", absatz.text)

        karte = {"absatz": absatz, "frame": frame, "text": text,
                 "grip": grip, "win": None, "top": 0, "hoehe": 0, "index": 0}

        def formatieren(vor, nach):
            try:
                s = text.index("sel.first")
                e = text.index("sel.last")
            except tk.TclError:
                text.insert("insert", vor + nach)
                return
            markt = text.get(s, e)
            text.delete(s, e)
            text.insert(s, vor + markt + nach)

        def einfuegen(snippet):
            text.insert("insert", snippet)
            text.focus_set()

        def abb_ref(nr):
            einfuegen(ABB_EINFUEGEN % nr)

        def var_ref(name):
            einfuegen("{{%s}}" % name)

        for label, vor, nach, tip in [
                ("F", r"\textbf{", "}", "fett"),
                ("K", r"\textit{", "}", "kursiv"),
                ("U", r"\underline{", "}", "unterstrichen")]:
            b = tk.Button(kopf, text=label, width=3, relief="flat", bd=0,
                          bg=F_KARTE_KOPF, activebackground=F_AKZENT_HELL,
                          activeforeground=F_AKZENT, font=self.f_fett,
                          command=lambda v=vor, n=nach: formatieren(v, n))
            b.pack(side="left", padx=1)
            self._tooltip(b, tip)

        # Variablen
        vm = tk.Menubutton(kopf, text="Var ▾", relief="flat", bd=0,
                           bg=F_KARTE_KOPF, font=self.f_klein)
        vmen = tk.Menu(vm, tearoff=0)

        def vmen_fuellen():
            vmen.delete(0, "end")
            werte = variablen_werte(self.projekt, self.aktuelles_dok)
            for k, anzeige in PROJEKT_STAMMDATEN:
                wert = werte.get(k, "") or "(leer)"
                vmen.add_command(label="%s = %s" % (anzeige, wert[:30]),
                                 command=lambda n=k: var_ref(n))
            vmen.add_separator()
            for k in ("auftragsnummer", "gutachtenstamm", "typ", "titel", "datum"):
                vmen.add_command(label="{{%s}}" % k,
                                 command=lambda n=k: var_ref(n))
        vm["menu"] = vmen
        vmen.configure(postcommand=vmen_fuellen)
        vm.pack(side="left", padx=1)
        self._tooltip(vm, "Variable einfügen")

        # Abbildungsverweise
        mb = tk.Menubutton(kopf, text="Abb ▾", relief="flat", bd=0,
                           bg=F_KARTE_KOPF, font=self.f_klein)
        menue = tk.Menu(mb, tearoff=0)

        def menue_fuellen():
            menue.delete(0, "end")
            if self.aktuelles_dok.abbildungen:
                for a in sorted(self.aktuelles_dok.abbildungen,
                                key=lambda x: x.nr):
                    titel = "Abbildung %d: %s" % (a.nr,
                                a.unterschrift[:40] or a.pfad)
                    menue.add_command(label=titel,
                                      command=lambda n=a.nr: abb_ref(n))
                menue.add_separator()
            else:
                menue.add_command(label="(noch keine Abbildungen –)",
                                  state="disabled")
            menue.add_command(label="Abbildungen verwalten …",
                              command=self.abbildungen_dialog)
        mb["menu"] = menue
        menue.configure(postcommand=menue_fuellen)
        mb.pack(side="left", padx=1)
        self._tooltip(mb, "Abbildungsverweis einfügen")

        # Textbausteine
        bm = tk.Menubutton(kopf, text="Baustein ▾", relief="flat", bd=0,
                          bg=F_KARTE_KOPF, font=self.f_klein)
        bmen = tk.Menu(bm, tearoff=0)

        def bmen_fuellen():
            bmen.delete(0, "end")
            if self.projekt.textbausteine:
                for b in self.projekt.textbausteine:
                    bmen.add_command(label=b.name,
                                     command=lambda t=b.text: einfuegen(t))
                bmen.add_separator()
            else:
                bmen.add_command(label="(noch keine Textbausteine –)",
                                 state="disabled")
            bmen.add_command(label="Textbausteine verwalten …",
                             command=self.baustein_dialog)
        bm["menu"] = bmen
        bmen.configure(postcommand=bmen_fuellen)
        bm.pack(side="left", padx=1)
        self._tooltip(bm, "Textbaustein einfügen")

        tk.Button(kopf, text="✕", width=3, relief="flat", bd=0,
                  bg=F_KARTE_KOPF, fg="#c23b3b", activebackground=F_AKZENT_HELL,
                  font=self.f_klein,
                  command=lambda: self._absatz_loeschen(absatz)
                  ).pack(side="right", padx=1)

        # Drag & Drop am Griff
        grip.bind("<Button-1>", lambda e: self._drag_start(karte))
        grip.bind("<B1-Motion>", lambda e: self._drag_bewegung(e, karte))
        grip.bind("<ButtonRelease-1>", lambda e: self._drag_ende(e, karte))
        return karte

    def _absatz_loeschen(self, absatz):
        kap = self.aktuell
        if absatz in kap.kinder:
            kap.kinder.remove(absatz)
        self.kapitel_anzeigen(kap)

    def neuer_absatz(self):
        kap = self.aktuell
        if not kap:
            messagebox.showinfo(APP_NAME, "Bitte zuerst ein Kapitel auswählen.")
            return
        self._sync_absaetze()
        absatz = Absatz("")
        kap.kinder.append(absatz)
        self.kapitel_anzeigen(kap)
        karten = [z for z in self.zeilen if z["art"] == "card"]
        if karten:
            self.canvas.yview_moveto(1.0)
            karten[-1]["karte"]["text"].focus_set()

    def _sync_absaetze(self):
        """Textinhalte der Karten in das Datenmodell zurück schreiben."""
        for zeile in self.zeilen:
            if zeile["art"] == "card":
                karte = zeile["karte"]
                karte["absatz"].text = karte["text"].get("1.0", "end")[:-1]

    # ---------------- Layout + Drag & Drop ----------------

    def _layout(self):
        c = self.canvas
        breite = max(c.winfo_width() - 24, 200)
        y = 12
        karten_nr = 0
        for zeile in self.zeilen:
            if zeile["art"] == "label":
                win = zeile["win"]
                zeile.setdefault(
                    "id", c.create_window(12, y, window=win, anchor="nw"))
                c.coords(zeile["id"], 12, y)
                c.itemconfigure(zeile["id"], width=breite)
                win.update_idletasks()
                y += win.winfo_reqheight() + 10
            else:
                karte = zeile["karte"]
                frame = karte["frame"]
                if karte["win"] is None:
                    karte["win"] = c.create_window(12, y, window=frame,
                                                   anchor="nw")
                c.coords(karte["win"], 12, y)
                c.itemconfigure(karte["win"], width=breite)
                frame.update_idletasks()
                hoehe = frame.winfo_reqheight()
                karte["top"] = y
                karte["hoehe"] = hoehe
                karte["index"] = karten_nr
                karten_nr += 1
                y += hoehe + 16     # sichtbarer Abstand zwischen Absätzen
        c.configure(scrollregion=(0, 0, breite + 24, y + 12))
        c.delete("ind")

    def _drag_start(self, karte):
        self.drag_karte = karte
        karte["frame"].config(highlightthickness=2,
                              highlightbackground=F_AKZENT)

    def _drag_ziel(self, event):
        y = self.canvas.canvasy(event.y_root - self.canvas.winfo_rooty())
        karten = [z["karte"] for z in self.zeilen if z["art"] == "card"]
        ziel = len(karten)
        for k in karten:
            if k is self.drag_karte:
                continue
            if y < k["top"] + k["hoehe"] / 2:
                ziel = k["index"]
                break
        return ziel, y

    def _drag_bewegung(self, event, karte):
        if self.drag_karte is not karte:
            return
        ziel, _ = self._drag_ziel(event)
        karten = [z["karte"] for z in self.zeilen if z["art"] == "card"]
        self.canvas.delete("ind")
        if not karten:
            return
        if ziel == 0:
            ly = karten[0]["top"] - 9
        else:
            vor = karten[ziel - 1]
            ly = vor["top"] + vor["hoehe"] + 9
        breite = self.canvas.winfo_width() - 24
        self.canvas.create_line(14, ly, 12 + breite, ly, fill=F_AKZENT,
                                width=2, tags="ind")

    def _drag_ende(self, event, karte):
        if self.drag_karte is not karte:
            return
        self.drag_karte = None
        karte["frame"].config(highlightthickness=1,
                              highlightbackground=F_KARTE_RAND)
        self.canvas.delete("ind")
        ziel, _ = self._drag_ziel(event)
        self._sync_absaetze()

        # Reihenfolge der Karten neu festlegen (nur relative Position der
        # Absätze; Unterkapitel-Plätze bleiben unverändert).
        karten = [z["karte"] for z in self.zeilen if z["art"] == "card"]
        alt = karten.index(karte)
        if ziel > alt:
            ziel -= 1
        if ziel == alt:
            self._layout()
            return
        karten.insert(ziel, karten.pop(alt))

        # Datenmodell: Absatz-Knoten auf ihre alten Plätze zurück sortieren
        kap = self.aktuell
        absatz_plaetze = [i for i, k in enumerate(kap.kinder)
                          if isinstance(k, Absatz)]
        for platz, k in zip(absatz_plaetze, karten):
            kap.kinder[platz] = k["absatz"]
        self.kapitel_anzeigen(kap)

    # ---------------- Rad / Scrollen ----------------

    def _rad(self, event):
        if event.num == 4 or getattr(event, "delta", 0) > 0:
            self.canvas.yview_scroll(-2, "units")
        else:
            self.canvas.yview_scroll(2, "units")

    def _rad_all(self, event):
        w = event.widget
        if isinstance(w, (tk.Text, ttk.Treeview)):
            return   # im Textfeld / Baum selbst scrollen lassen
        self._rad(event)

    # ---------------- Dialoge ----------------

    def _tooltip(self, widget, text):
        def zeig(e):
            self.tip = tk.Toplevel(self)
            self.tip.wm_overrideredirect(True)
            self.tip.wm_geometry("+%d+%d" % (e.x_root + 12, e.y_root + 12))
            tk.Label(self.tip, text=text, bg="#1f2430", fg="#ffffff", bd=0,
                     padx=8, pady=4, font=(self.f_fam, 8)).pack()

        def weg(_e=None):
            if hasattr(self, "tip"):
                self.tip.destroy()
                del self.tip
        widget.bind("<Enter>", zeig)
        widget.bind("<Leave>", weg)

    def stammdaten_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Projekt-Stammdaten")
        dlg.transient(self)
        dlg.grab_set()
        dlg.resizable(False, False)
        tk.Label(dlg, text="Gutachtenstamm-Nummer:", anchor="w").grid(
            row=0, column=0, sticky="w", padx=10, pady=4)
        stamm_e = tk.Entry(dlg, width=40)
        stamm_e.grid(row=0, column=1, padx=(0, 10), pady=4)
        stamm_e.insert(0, self.projekt.stamm)
        eintraege = {}
        for i, (schluessel, anzeige) in enumerate(PROJEKT_STAMMDATEN, 1):
            tk.Label(dlg, text=anzeige + ":", anchor="w").grid(
                row=i, column=0, sticky="w", padx=10, pady=4)
            e = tk.Entry(dlg, width=40)
            e.grid(row=i, column=1, padx=(0, 10), pady=4)
            e.insert(0, self.projekt.stammdaten.get(schluessel, ""))
            eintraege[schluessel] = e

        def uebernehmen():
            self.projekt.stamm = stamm_e.get().strip() or self.projekt.stamm
            for schluessel, e in eintraege.items():
                self.projekt.stammdaten[schluessel] = e.get().strip()
            dlg.destroy()
            self.dokumente_aktualisieren(self.aktuelles_dok)
            self._status()
        ttk.Button(dlg, text="Übernehmen", command=uebernehmen).grid(
            row=len(PROJEKT_STAMMDATEN) + 1, column=0, columnspan=2, pady=10)
        dlg.bind("<Return>", lambda e: uebernehmen())

    def baustein_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Textbaustein-Bibliothek")
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("820x480")

        links = ttk.Frame(dlg)
        links.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        self._baustein_tv = ttk.Treeview(links, show="tree", height=18,
                                         selectmode="browse")
        self._baustein_tv.pack(fill="both", expand=True)
        self._baustein_tv.bind("<<TreeviewSelect>>", self._baustein_gewaehlt)

        rechts = ttk.Frame(dlg)
        rechts.pack(side="right", fill="both", expand=True, padx=(0, 10),
                    pady=10)
        self._baustein_name = tk.Entry(rechts, font=("", 10, "bold"))
        self._baustein_name.pack(fill="x", pady=(0, 4))
        self._baustein_text = tk.Text(rechts, height=16, wrap="word")
        self._baustein_text.pack(fill="both", expand=True)

        def tv_fuellen(ausgewaehlt=None):
            tv = self._baustein_tv
            tv.delete(*tv.get_children())
            for b in self.projekt.textbausteine:
                iid = tv.insert("", "end", text=b.name)
                if b is ausgewaehlt:
                    tv.selection_set(iid)

        def neu():
            b = Textbaustein("Neuer Baustein", "")
            self.projekt.textbausteine.append(b)
            tv_fuellen(b)
            self._baustein_gewaehlt()
            self._baustein_name.focus_set()

        def speichern():
            b = self._baustein_aktuell()
            if b is None:
                return
            b.name = self._baustein_name.get().strip() or b.name
            b.text = self._baustein_text.get("1.0", "end")[:-1]
            tv_fuellen(b)

        def loeschen():
            b = self._baustein_aktuell()
            if b and messagebox.askyesno(dlg, APP_NAME, "Textbaustein »%s« "
                                         "löschen?" % b.name):
                self.projekt.textbausteine.remove(b)
                tv_fuellen()

        bf = ttk.Frame(rechts)
        bf.pack(fill="x", pady=4)
        for text, cmd in [("Neu", neu), ("Speichern", speichern),
                          ("Löschen", loeschen)]:
            ttk.Button(bf, text=text, command=cmd).pack(side="left",
                                                        padx=(0, 4))
        ttk.Button(bf, text="Schließen", command=dlg.destroy).pack(side="right")
        tv_fuellen()

    def _baustein_aktuell(self):
        sel = self._baustein_tv.selection()
        if not sel:
            return None
        name = self._baustein_tv.item(sel[0], "text")
        for b in self.projekt.textbausteine:
            if b.name == name:
                return b
        return None

    def _baustein_gewaehlt(self, _event=None):
        b = self._baustein_aktuell()
        if b is None:
            return
        self._baustein_name.delete(0, "end")
        self._baustein_name.insert(0, b.name)
        self._baustein_text.delete("1.0", "end")
        self._baustein_text.insert("1.0", b.text)

    def abbildungen_dialog(self):
        dok = self.aktuelles_dok
        if not dok:
            messagebox.showinfo(APP_NAME, "Kein Dokument ausgewählt.")
            return
        dlg = tk.Toplevel(self)
        dlg.title("Abbildungen (Anlagen) – %s-%02d" %
                  (self.projekt.stamm, dok.nummer))
        dlg.transient(self)
        dlg.grab_set()
        dlg.geometry("780x360")

        spalten = ("nr", "pfad", "unterschrift")
        tv = ttk.Treeview(dlg, columns=spalten, show="headings",
                          selectmode="browse")
        for sid, ueber, breite in [("nr", "Nr.", 50),
                                   ("pfad", "Bilddatei", 340),
                                   ("unterschrift", "Bildunterschrift", 300)]:
            tv.heading(sid, text=ueber)
            tv.column(sid, width=breite, anchor="w")
        tv.pack(fill="both", expand=True, padx=10, pady=10)

        def fuellen():
            tv.delete(*tv.get_children())
            for a in sorted(dok.abbildungen, key=lambda x: x.nr):
                tv.insert("", "end", iid=str(a.nr),
                          values=(a.nr, a.pfad, a.unterschrift))
        fuellen()

        def hinzufuegen():
            pfad = filedialog.askopenfilename(
                parent=dlg, title="Bild auswählen",
                filetypes=[("Bilder", "*.jpg *.jpeg *.png *.gif *.pdf"),
                           ("Alle Dateien", "*.*")])
            if not pfad:
                return
            unterschrift = simpledialog.askstring(
                APP_NAME, "Bildunterschrift für Abbildung %d:" %
                dok.naechste_abbildungsnummer()) or ""
            dok.abbildungen.append(Abbildung(
                dok.naechste_abbildungsnummer(), pfad, unterschrift))
            fuellen()

        def loeschen():
            sel = tv.selection()
            if not sel:
                return
            nr = int(sel[0])
            dok.abbildungen = [a for a in dok.abbildungen if a.nr != nr]
            fuellen()

        bf = ttk.Frame(dlg)
        bf.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bf, text="Bild hinzufügen …", command=hinzufuegen).pack(side="left")
        ttk.Button(bf, text="Ausgewählte Abbildung entfernen",
                   command=loeschen).pack(side="left", padx=6)
        ttk.Button(bf, text="Schließen", command=dlg.destroy).pack(side="right")
        tk.Label(dlg, text="Hinweis: Nummern bleiben stabil; bestehende "
                  "Verweise (Abbildung~\\ref{fig:N}) zeigen weiterhin auf "
                  "dieselbe Abbildung.", fg="#666").pack(side="bottom",
                                                         padx=10, pady=4)

    # ---------------- Datei ----------------

    def _status(self):
        dok_info = ""
        if self.aktuelles_dok:
            dok_info = "  |  Dokument: %s" % self.projekt.volle_nummer(
                self.aktuelles_dok)
        self.status.config(text="Datei: %s%s" %
                           (self.datei or "(ungespeichert)", dok_info))

    def oeffnen(self):
        pfad = filedialog.askopenfilename(
            title="Projekt öffnen", filetypes=[("Gutachten-Projekt", "*.xml"),
                                              ("Alle Dateien", "*.*")])
        if not pfad:
            return
        try:
            self.projekt = projekt_from_xml(pfad)
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Datei konnte nicht geöffnet "
                                 "werden:\n%s" % exc)
            return
        self.datei = pfad
        self._status()
        self.dokumente_aktualisieren()
        if self.projekt.dokumente:
            self.dokument_waehlen(self.projekt.dokumente[0])
        self.title("%s – %s" % (APP_NAME, os.path.basename(pfad)))

    def speichern(self, unter=False):
        self._sync_absaetze()
        if unter or not self.datei:
            pfad = filedialog.asksaveasfilename(
                title="Projekt speichern", defaultextension=".xml",
                filetypes=[("Gutachten-Projekt", "*.xml")])
            if not pfad:
                return
            self.datei = pfad
        try:
            projekt_to_xml(self.projekt).write(self.datei,
                                               encoding="utf-8",
                                               xml_declaration=True)
        except Exception as exc:
            messagebox.showerror(APP_NAME, "Speichern fehlgeschlagen:\n%s" % exc)
            return
        self._status()
        self.title("%s – %s" % (APP_NAME, os.path.basename(self.datei)))

    # ---------------- LaTeX / PDF ----------------

    def latex_exportieren(self):
        if not self.aktuelles_dok:
            return
        self._sync_absaetze()
        pfad = filedialog.asksaveasfilename(
            title="LaTeX exportieren", defaultextension=".tex",
            filetypes=[("LaTeX", "*.tex")])
        if not pfad:
            return
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(latex_source(self.projekt, self.aktuelles_dok))
        self.status.config(text="LaTeX exportiert: %s" % pfad)

    def latex_vorschau(self):
        if not self.aktuelles_dok:
            return
        self._sync_absaetze()
        dlg = tk.Toplevel(self)
        dlg.title("LaTeX-Vorschau – %s-%02d" %
                  (self.projekt.stamm, self.aktuelles_dok.nummer))
        dlg.geometry("900x700")
        t = tk.Text(dlg, font=("Courier", 10), wrap="none")
        sb = ttk.Scrollbar(dlg, command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        t.insert("1.0", latex_source(self.projekt, self.aktuelles_dok))
        t.config(state="disabled")

    def pdf_kompilieren(self):
        dok = self.aktuelles_dok
        if not dok:
            return
        self._sync_absaetze()
        exe = shutil.which("pdflatex") or shutil.which("xelatex")
        if not exe:
            messagebox.showwarning(
                APP_NAME,
                "Keine TeX-Distribution gefunden (pdflatex/xelatex).\n"
                "Bitte TeX Live, MiKTeX oder MacTeX installieren – oder "
                "»LaTeX exportieren« verwenden.")
            return
        ziel = filedialog.asksaveasfilename(
            title="PDF erzeugen unter", defaultextension=".pdf",
            initialfile="%s-%02d" % (self.projekt.stamm, dok.nummer),
            filetypes=[("PDF", "*.pdf")])
        if not ziel:
            return

        tmp = tempfile.mkdtemp(prefix="gutachten_")
        try:
            bildpfade = {}
            for a in dok.abbildungen:
                if a.pfad and os.path.exists(a.pfad):
                    flach = "abb_%d%s" % (a.nr,
                                          os.path.splitext(a.pfad)[1].lower())
                    shutil.copy(a.pfad, os.path.join(tmp, flach))
                    bildpfade[a.pfad] = flach
            quelle = latex_source(self.projekt, dok, bildpfade)
            tex_datei = os.path.join(tmp, "gutachten.tex")
            with open(tex_datei, "w", encoding="utf-8") as f:
                f.write(quelle)
            umgebung = os.environ.copy()
            umgebung["TEXINPUTS"] = tmp + os.pathsep
            fehler = None
            for _durchlauf in (1, 2):   # 2 Durchläufe für Querverweise
                erg = subprocess.run(
                    [exe, "-interaction=nonstopmode", "gutachten.tex"],
                    cwd=tmp, capture_output=True, text=True, env=umgebung)
                if erg.returncode != 0:
                    fehler = erg.stdout[-3000:]
                    break
            pdf_tmp = os.path.join(tmp, "gutachten.pdf")
            if fehler is None and os.path.exists(pdf_tmp):
                shutil.copy(pdf_tmp, ziel)
                if sys.platform == "win32":
                    os.startfile(ziel)
                self.status.config(text="PDF erzeugt: %s" % ziel)
                messagebox.showinfo(APP_NAME, "PDF wurde erzeugt:\n%s" % ziel)
            else:
                log = tk.Toplevel(self)
                log.title("LaTeX-Fehler")
                t = tk.Text(log, font=("Courier", 9), wrap="none")
                t.pack(fill="both", expand=True)
                t.insert("1.0", fehler or "PDF wurde nicht erzeugt.")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def hilfe_anzeigen(self):
        messagebox.showinfo(APP_NAME + " – Kurzanleitung", __doc__)


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
