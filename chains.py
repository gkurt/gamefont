"""Hand-written class-based chaining lookups.

Rules with long backtracks become thousands of coverage-based subtables as feature
code, which is slow to compile and too big for HarfBuzz to accept.
"""
from fontTools.otlLib.builder import buildCoverage
from fontTools.ttLib import newTable
from fontTools.ttLib.tables import otTables as ot


def _classdef(classes):
    table = ot.ClassDef()
    table.classDefs = {g: n for n, glyphs in classes.items() for g in glyphs}
    return table


def chain_subtable(font, first, backtrack, rules, second=()):
    """Rules for a `first` glyph (then a `second` one, if given).

    backtrack: {class number: glyphs}, later classes win.
    rules: [(backtrack classes nearest first, lookup index)]; the first match applies its
    lookup to the last input glyph.
    """
    st = ot.ChainContextSubst()
    st.Format = 2
    st.Coverage = buildCoverage(first, font.getReverseGlyphMap())
    st.BacktrackClassDef = _classdef(backtrack)
    st.InputClassDef = _classdef({1: first, 2: second})
    st.LookAheadClassDef = _classdef({})
    group = ot.ChainSubClassSet()
    group.ChainSubClassRule = []
    for classes, lookup in rules:
        record = ot.SubstLookupRecord()
        record.SequenceIndex, record.LookupListIndex = int(bool(second)), lookup
        rule = ot.ChainSubClassRule()
        rule.Backtrack, rule.LookAhead = list(classes), []
        rule.Input = [2] if second else []
        rule.SubstLookupRecord = [record]
        group.ChainSubClassRule.append(rule)
    st.ChainSubClassSet = [None, group] + [None] * bool(second)
    return st


def fill_lookup(font, index, subtables):
    """Replaces a placeholder lookup's contents."""
    lookup = font["GSUB"].table.LookupList.Lookup[index]
    lookup.LookupType, lookup.SubTable = 7, []
    for st in subtables:
        extension = ot.ExtensionSubst()
        extension.Format, extension.ExtSubTable = 1, st
        lookup.SubTable.append(extension)
    lookup.SubTableCount = len(lookup.SubTable)


IGNORE_BASES, IGNORE_MARKS, USE_SET = 2, 8, 16


class Contexts:
    """Builds coverage-based rules that can run several lookups in any order, and lookups
    that skip glyphs. What can be skipped is declared as `bases` or `marks`."""

    def __init__(self, font, names):
        self.font, self.gids, self.cache = font, font.getReverseGlyphMap(), {}
        self.names = {n: i for i, n in enumerate(names)}
        self.bases, self.marks, self.sets = [], [], []

    def fill(self, name, subtables, flag=0, see=None):
        """see: the only marks this lookup does not skip."""
        fill_lookup(self.font, self.names[name], subtables)
        lookup = self.font["GSUB"].table.LookupList.Lookup[self.names[name]]
        lookup.LookupFlag = flag
        if see is not None:
            see = sorted(set(see), key=self.gids.get)
            if see not in self.sets:
                self.sets.append(see)
            lookup.LookupFlag |= USE_SET
            lookup.MarkFilteringSet = self.sets.index(see)

    def finish(self):
        """Writes the GDEF table that the flags refer to."""
        self.font["GDEF"] = newTable("GDEF")
        gdef = self.font["GDEF"].table = ot.GDEF()
        gdef.Version = 0x00010002
        gdef.AttachList = gdef.LigCaretList = gdef.MarkAttachClassDef = None
        gdef.GlyphClassDef = ot.GlyphClassDef()
        gdef.GlyphClassDef.classDefs = dict.fromkeys(self.bases, 1) | dict.fromkeys(self.marks, 3)
        sets = gdef.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
        sets.MarkSetTableFormat = 1
        sets.Coverage = [buildCoverage(s, self.gids) for s in self.sets]
        sets.MarkSetCount = len(sets.Coverage)

    def coverage(self, glyphs):
        key = (glyphs,) if isinstance(glyphs, str) else tuple(glyphs)
        if key not in self.cache:
            self.cache[key] = buildCoverage(key, self.gids)
        return self.cache[key]

    def rule(self, back, inputs, records, look=()):
        """back: glyph sets nearest first. records: [(input index, lookup name)]."""
        st = ot.ChainContextSubst()
        st.Format = 3
        st.BacktrackCoverage = [self.coverage(g) for g in back]
        st.InputCoverage = [self.coverage(g) for g in inputs]
        st.LookAheadCoverage = [self.coverage(g) for g in look]
        st.SubstLookupRecord = []
        for at, name in records:
            record = ot.SubstLookupRecord()
            record.SequenceIndex, record.LookupListIndex = at, self.names[name]
            st.SubstLookupRecord.append(record)
        return st
