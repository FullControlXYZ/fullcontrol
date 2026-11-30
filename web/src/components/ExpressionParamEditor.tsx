/**
 * Expression parameter editor (safe expression engine).
 *
 * Textarea with live parse feedback from the TS parser (the same engine the
 * Python core uses), insert-variable buttons, and a function reference.
 * Never evaluates untrusted input at render time beyond the parser — the
 * parse itself is the feedback, and it is identical to the server's errors.
 */

import { useMemo, useRef, useState } from "react";
import { Expr } from "../lib/geometry/expr";

interface ExpressionParamEditorProps {
  value: string;
  onChange: (expression: string) => void;
}

const VARIABLE_BUTTONS = [
  { label: "theta", hint: "Section angle (radians)" },
  { label: "u", hint: "Height fraction (0–1)" },
  { label: "t", hint: "Turn number" },
  { label: "z", hint: "Height (mm)" },
];

const FUNCTION_REFERENCE = [
  ["sin cos tan", "trigonometric functions"],
  ["asin acos atan", "inverse trig (radians)"],
  ["atan2(y, x)", "argument of (x, y)"],
  ["abs sqrt exp ln log10", "unary math"],
  ["pow(a, b)", "power"],
  ["min(a, b, ...) max(a, b, ...)", "variadic"],
  ["floor ceil round", "round half away from zero"],
  ["sign(x)", "-1, 0 or 1"],
  ["mod(a, b)", "Python modulo (sign of divisor)"],
  ["hypot(x, y)", "sqrt(x^2 + y^2)"],
  ["clamp(x, lo, hi)", "bound"],
];

export default function ExpressionParamEditor({ value, onChange }: ExpressionParamEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [focused, setFocused] = useState(false);

  const error = useMemo(() => {
    if (!value.trim()) return null;
    try {
      new Expr(value);
      return null;
    } catch (err) {
      return err instanceof Error ? err.message : String(err);
    }
  }, [value]);

  const insert = (token: string) => {
    const el = textareaRef.current;
    if (!el) {
      onChange(value + token);
      return;
    }
    const start = el.selectionStart ?? value.length;
    const end = el.selectionEnd ?? value.length;
    const next = value.slice(0, start) + token + value.slice(end);
    onChange(next);
    // Restore focus + cursor after the state update.
    requestAnimationFrame(() => {
      el.focus();
      const pos = start + token.length;
      el.setSelectionRange(pos, pos);
    });
  };

  return (
    <div className="expression-editor">
      <div className="expression-vars" aria-label="Insert variable">
        {VARIABLE_BUTTONS.map((v) => (
          <button
            key={v.label}
            type="button"
            className="ghost-btn var-btn"
            title={v.hint}
            onClick={() => insert(v.label)}
          >
            {v.label}
          </button>
        ))}
      </div>
      <textarea
        ref={textareaRef}
        className={`expression-textarea${error ? " invalid" : ""}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        rows={3}
        spellCheck={false}
        aria-label="Expression"
        aria-invalid={!!error}
        aria-describedby={error ? "expression-error" : undefined}
      />
      {error && (
        <p className="expression-error" id="expression-error" role="alert">
          {error}
        </p>
      )}
      {focused && !error && (
        <p className="expression-hint">Press Tab or click outside to apply. The same parser runs server-side.</p>
      )}
      <details className="expression-help">
        <summary>Function reference</summary>
        <ul className="expression-help-list">
          {FUNCTION_REFERENCE.map(([fn, desc]) => (
            <li key={fn}>
              <code>{fn}</code>
              <span>{desc}</span>
            </li>
          ))}
        </ul>
        <p className="expression-help-note">
          Constants: <code>pi</code> <code>tau</code> <code>e</code> · Grammar: <code>expr := term (('+' | '-') term)*</code>,
          <code> term := factor (('*' | '/') factor)*</code>, <code> factor := unary ('^' factor)?</code>,
          <code> unary := '-' unary | primary</code>, <code> primary := NUMBER | IDENT '(' expr (',' expr)* ')' | IDENT | '(' expr ')'</code>
        </p>
      </details>
    </div>
  );
}
