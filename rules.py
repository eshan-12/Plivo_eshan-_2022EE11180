import re
from typing import List
from rapidfuzz import process, fuzz

EMAIL_TOKEN_PATTERNS = [
    # Handle spoken 'at' and '@' symbol - but be careful about word boundaries
    # This should only match 'at' as a standalone word, not within words
    (r'\bat\b', '@'),
    (r'@', '@'),  # already an @
    (r'\bat sign\b', '@'),
    (r'\batsign\b', '@'),
    # Handle 'dot' and 'period'
    (r'\b(dot|period|full stop)\b', '.'),
    # Handle common email domain names spoken
    (r'\b(g ?mail|G ?mail)\b', 'gmail'),
    (r'\b(y ?ahoo|Y ?ahoo)\b', 'yahoo'),
    (r'\b(out ?look|Out ?look)\b', 'outlook'),
    # Fix domain extensions missing dot
    (r'(gmail|yahoo|outlook)(?=com|org|co\b)', lambda m: m.group(1) + '.'),
    # Remove spaces around @ and . inside emails (do this last)
    (r'\s*@\s*', '@'),
    (r'\s*\.\s*', '.')
]

def collapse_spelled_letters(s: str) -> str:
    # Collapse sequences like 'g m a i l' -> 'gmail'
    tokens = s.split()
    out = []
    i = 0
    while i < len(tokens):
        # lookahead for sequences of single letters
        if all(len(t)==1 for t in tokens[i:i+5]) and i+4 <= len(tokens):
            out.append(''.join(tokens[i:i+5]))
            i += 5
        else:
            out.append(tokens[i])
            i += 1
    return ' '.join(out)

def normalize_email_tokens(s: str) -> str:
    """Normalize email tokens, being careful to only apply patterns to actual emails."""
    s2 = s
    s2 = collapse_spelled_letters(s2)
    
    # Handle email domain spoken forms
    s2 = re.sub(r'\b(g ?mail)\b', 'gmail', s2, flags=re.IGNORECASE)
    s2 = re.sub(r'\b(y ?ahoo)\b', 'yahoo', s2, flags=re.IGNORECASE)
    s2 = re.sub(r'\b(out ?look)\b', 'outlook', s2, flags=re.IGNORECASE)
    
    # Fix domain extensions missing dot: gmailcom -> gmail.com
    s2 = re.sub(r'(gmail|yahoo|outlook)(com|org|co)(?![a-z])', lambda m: m.group(1) + '.' + m.group(2), s2, flags=re.IGNORECASE)
    
    # Handle "dot" -> "." (for email domains)
    s2 = re.sub(r'\b(dot|period|full stop)\b', '.', s2, flags=re.IGNORECASE)
    
    # Handle email markers (at sign, etc.) only in email context
    s2 = re.sub(r'\b(at sign|atsign)\b', '@', s2, flags=re.IGNORECASE)
    
    # Remove extra spaces around @ and . within email patterns (multiple spaces become one)
    s2 = re.sub(r'([a-z0-9_-])\s+@\s+([a-z0-9])', r'\1@\2', s2, flags=re.IGNORECASE)
    s2 = re.sub(r'([a-z0-9])\s+\.\s+([a-z])', r'\1.\2', s2, flags=re.IGNORECASE)
    
    return s2

# Numbers: handle 'double nine', 'triple zero', 'oh' for zero
NUM_WORD = {
    'zero':'0','oh':'0','one':'1','two':'2','three':'3','four':'4','five':'5',
    'six':'6','seven':'7','eight':'8','nine':'9'
}

def words_to_digits(seq: List[str]) -> str:
    out = []
    i = 0
    while i < len(seq):
        tok = seq[i].lower()
        if tok in ('double','triple') and i+1 < len(seq):
            times = 2 if tok=='double' else 3
            nxt = seq[i+1].lower()
            if nxt in NUM_WORD:
                out.append(NUM_WORD[nxt]*times)
                i += 2
                continue
        if tok in NUM_WORD:
            out.append(NUM_WORD[tok])
            i += 1
        else:
            # stop on first non-number word in a numeric phrase
            i += 1
    return ''.join(out)

def normalize_numbers_spoken(s: str) -> str:
    # Replace simple spoken digit sequences with digits
    tokens = s.split()
    out = []
    i = 0
    while i < len(tokens):
        # greedy take up to 8 tokens for number
        window = tokens[i:i+8]
        wd = words_to_digits(window)
        if len(wd) >= 2:  # treat as a number
            out.append(wd)
            i += len(window)  # move past window
        else:
            out.append(tokens[i])
            i += 1
    return ' '.join(out)

def normalize_currency(s: str) -> str:
    """Format currency with Indian number grouping: 1,23,45,678"""
    # Replace 'rupees ...' preceding digits with ₹
    s = re.sub(r'\brupees\s+', '₹', s, flags=re.IGNORECASE)
    
    def indian_group(num_str):
        """Format number with Indian grouping: 1,23,45,678"""
        # Remove existing commas/dots/spaces
        x = re.sub('[^0-9]', '', str(num_str))
        if len(x) <= 3: 
            return x
        # Last 3 digits, then groups of 2 from the right
        last3 = x[-3:]
        rest = x[:-3]
        parts = []
        while len(rest) > 0:
            if len(rest) > 2:
                parts.insert(0, rest[-2:])
                rest = rest[:-2]
            else:
                parts.insert(0, rest)
                rest = ''
        return ','.join(parts + [last3])
    
    # Match ₹ followed by optional space and digits (with optional existing formatting)
    # Capture any trailing space separately to preserve it
    def repl(m):
        matched = m.group(0)
        # Check if there's a trailing space
        has_trailing_space = matched.endswith(' ')
        # Extract just the digits
        digits = re.sub('[^0-9]', '', matched)
        if not digits: 
            return matched
        try:
            formatted = '₹' + indian_group(digits)
            if has_trailing_space:
                formatted += ' '
            return formatted
        except Exception:
            return matched
    
    # Match ₹ followed by any numbers/spaces/commas
    s = re.sub(r'₹[\s0-9,]*', repl, s)
    
    return s

def correct_names_with_lexicon(s: str, names_lex: List[str], threshold: int = 90) -> str:
    tokens = s.split()
    out = []
    for t in tokens:
        best = process.extractOne(t, names_lex, scorer=fuzz.ratio)
        if best and best[1] >= threshold:
            out.append(best[0])
        else:
            out.append(t)
    return ' '.join(out)

def generate_candidates(text: str, names_lex: List[str]) -> List[str]:
    cands = []
    t = text
    
    # Candidate 1: FULL processing (email + numbers + currency + names) - BEST
    t1 = normalize_email_tokens(t)
    t1 = normalize_numbers_spoken(t1)
    t1 = normalize_currency(t1)
    t1 = correct_names_with_lexicon(t1, names_lex)
    cands.append(t1)

    # Candidate 2: Email + names only (fallback)
    t2 = correct_names_with_lexicon(normalize_email_tokens(text), names_lex)
    if t2 != t1:
        cands.append(t2)

    # Candidate 3: Currency + numbers only (fallback)
    t3 = normalize_currency(normalize_numbers_spoken(text))
    if t3 != t1 and t3 != t2:
        cands.append(t3)

    # Candidate 4: Original (fallback)
    if text != t1 and text != t2 and text != t3:
        cands.append(text)

    # Return top 3 candidates (but keep t1 first)
    return cands[:3]
