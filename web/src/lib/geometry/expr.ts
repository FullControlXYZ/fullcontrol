/**
 * Safe expression mini-language (TypeScript mirror of
 * services/api/app/geometry/expr.py).
 *
 * The expression engine is the core of the advanced shape creator: users type
 * math like `8 + 3*sin(3*theta) + 1.5*cos(7*theta)` and it becomes a shape.
 * It NEVER uses eval — a tiny tokenizer + recursive-descent parser + tree-walking
 * evaluator, with the grammar documented below. The Python implementation is
 * the source of truth; the two are kept equivalent by the shared golden vectors
 * (tests/fixtures/golden) and by this comment-identical structure.
 *
 * Grammar (identical in both implementations):
 *
 *   expr   := term (('+' | '-') term)*
 *   term   := factor (('*' | '/') factor)*
 *   factor := unary ('^' factor)?
 *   unary  := '-' unary | primary
 *   primary := NUMBER | IDENT '(' expr (',' expr)* ')' | IDENT | '(' expr ')'
 *
 * Variables:  theta (radians, 0..2*pi, section angle), u (height fraction 0..1),
 *             t (turn number), z (height in mm)
 * Constants:  pi, tau, e
 * Functions:  sin cos tan asin acos atan atan2 abs sqrt exp ln log10 pow min max
 *             floor ceil round sign mod hypot clamp
 *
 * Hard limits (validated at parse time, before any evaluation):
 *   - expression <= 512 characters
 *   - <= 200 AST nodes
 *   - <= 24 function calls
 *   - nesting depth <= 32
 *
 * All errors are structured, user-readable GeometryError messages — never
 * raw exceptions leaking to the client. The engine is pure: a deterministic
 * function of (expression, variables). No randomness, no time, no I/O.
 */

import { GeometryError } from "./shapes.ts";

export const MAX_CHARS = 512;
export const MAX_NODES = 200;
export const MAX_CALLS = 24;
export const MAX_DEPTH = 32;

const CONSTANTS: Record<string, number> = {
  pi: Math.PI,
  tau: 2.0 * Math.PI,
  e: Math.E,
};

const VARIABLES = new Set(["theta", "u", "t", "z"]);

// --- tokenizer ───────────────────────────────────────────────────────────────

interface Token {
  kind: "number" | "ident" | "op" | "eof";
  value: string;
  column: number;
}

const OPERATORS = new Set(["+", "-", "*", "/", "^", "(", ")", ","]);

const NUMBER_RE = /^\d+(\.\d+)?([eE][+-]?\d+)?$/;

function tokenize(source: string): Token[] {
  if (source.length > MAX_CHARS) {
    throw new GeometryError(`expr: expression is too long (${source.length} chars > ${MAX_CHARS})`);
  }
  const tokens: Token[] = [];
  let i = 0;
  const n = source.length;
  while (i < n) {
    const ch = source[i];
    if (ch === " " || ch === "\t" || ch === "\r" || ch === "\n") {
      i++;
      continue;
    }
    const column = i + 1; // 1-based column, for user-facing errors
    if (/[0-9]/.test(ch) || (ch === "." && i + 1 < n && /[0-9]/.test(source[i + 1]))) {
      let j = i;
      while (j < n && (/[0-9]/.test(source[j]) || source[j] === ".")) j++;
      // optional exponent
      if (j < n && (source[j] === "e" || source[j] === "E")) {
        let k = j + 1;
        if (k < n && (source[k] === "+" || source[k] === "-")) k++;
        if (k < n && /[0-9]/.test(source[k])) {
          j = k;
          while (j < n && /[0-9]/.test(source[j])) j++;
        }
      }
      const text = source.slice(i, j);
      if (!NUMBER_RE.test(text)) {
        throw new GeometryError(`expr: invalid number '${text}' at column ${column}`);
      }
      tokens.push({ kind: "number", value: text, column });
      i = j;
      continue;
    }
    if (/[a-zA-Z_]/.test(ch)) {
      let j = i;
      while (j < n && (/[a-zA-Z0-9_]/.test(source[j]))) j++;
      tokens.push({ kind: "ident", value: source.slice(i, j), column });
      i = j;
      continue;
    }
    if (OPERATORS.has(ch)) {
      tokens.push({ kind: "op", value: ch, column });
      i++;
      continue;
    }
    throw new GeometryError(`expr: unexpected character '${ch}' at column ${column}`);
  }
  tokens.push({ kind: "eof", value: "", column: n + 1 });
  return tokens;
}

// --- AST ────────────────────────────────────────────────────────────────────
// AST nodes are plain objects (same style as the Python core):
//   {kind: "number", value: number}
//   {kind: "ident", name: string}
//   {kind: "unary", op: "-", operand: ExprNode}
//   {kind: "binary", op: "+"|"-"|"*"|"/"|"^", left: Expr, right: Expr}
//   {kind: "call", name: string, args: ExprNode[]}

export type ExprNode =
  | { kind: "number"; value: number }
  | { kind: "ident"; name: string }
  | { kind: "unary"; op: "-"; operand: ExprNode }
  | { kind: "binary"; op: "+" | "-" | "*" | "/" | "^"; left: ExprNode; right: ExprNode }
  | { kind: "call"; name: string; args: ExprNode[] };

// --- parser ─────────────────────────────────────────────────────────────────

class Parser {
  private pos = 0;
  private nodes = 0;
  private calls = 0;
  private depth = 0;

  private tokens: Token[];

  constructor(tokens: Token[]) {
    this.tokens = tokens;
  }

  peek(): Token {
    return this.tokens[this.pos];
  }

  next(): Token {
    const tok = this.tokens[this.pos];
    if (tok.kind !== "eof") this.pos++;
    return tok;
  }

  expectOp(op: string): Token {
    const tok = this.peek();
    if (tok.kind === "eof") {
      throw new GeometryError(`expr: expected '${op}', got end of expression at column ${tok.column}`);
    }
    if (tok.kind !== "op" || tok.value !== op) {
      throw new GeometryError(`expr: expected '${op}' at column ${tok.column}`);
    }
    return this.next();
  }

  count(): void {
    this.nodes++;
    if (this.nodes > MAX_NODES) {
      throw new GeometryError(`expr: too many nodes (${this.nodes} > ${MAX_NODES})`);
    }
  }

  call(): void {
    this.calls++;
    if (this.calls > MAX_CALLS) {
      throw new GeometryError(`expr: too many function calls (${this.calls} > ${MAX_CALLS})`);
    }
  }

  enter(): void {
    this.depth++;
    if (this.depth > MAX_DEPTH) {
      throw new GeometryError(`expr: nesting too deep (${this.depth} > ${MAX_DEPTH})`);
    }
  }

  leave(): void {
    this.depth--;
  }

  parseExpr(): ExprNode {
    let node = this.parseTerm();
    for (;;) {
      const tok = this.peek();
      if (tok.kind === "op" && (tok.value === "+" || tok.value === "-")) {
        this.next();
        this.enter();
        const right = this.parseTerm();
        this.leave();
        this.count();
        node = { kind: "binary", op: tok.value, left: node, right };
      } else {
        return node;
      }
    }
  }

  private parseTerm(): ExprNode {
    let node = this.parseFactor();
    for (;;) {
      const tok = this.peek();
      if (tok.kind === "op" && (tok.value === "*" || tok.value === "/")) {
        this.next();
        this.enter();
        const right = this.parseFactor();
        this.leave();
        this.count();
        node = { kind: "binary", op: tok.value, left: node, right };
      } else {
        return node;
      }
    }
  }

  private parseFactor(): ExprNode {
    let node = this.parseUnary();
    const tok = this.peek();
    if (tok.kind === "op" && tok.value === "^") {
      this.next();
      this.enter();
      const right = this.parseFactor(); // right-associative
      this.leave();
      this.count();
      node = { kind: "binary", op: "^", left: node, right };
    }
    return node;
  }

  private parseUnary(): ExprNode {
    const tok = this.peek();
    if (tok.kind === "op" && tok.value === "-") {
      this.next();
      this.enter();
      const operand = this.parseUnary();
      this.leave();
      this.count();
      return { kind: "unary", op: "-", operand };
    }
    return this.parsePrimary();
  }

  private parsePrimary(): ExprNode {
    const tok = this.peek();
    if (tok.kind === "number") {
      this.next();
      this.count();
      return { kind: "number", value: parseFloat(tok.value) };
    }
    if (tok.kind === "ident") {
      this.next();
      const name = tok.value;
      const nxt = this.peek();
      if (nxt.kind === "op" && nxt.value === "(") {
        // function call
        this.next();
        this.enter();
        const args: ExprNode[] = [];
        if (!(this.peek().kind === "op" && this.peek().value === ")")) {
          args.push(this.parseExpr());
          for (;;) {
            const tok2 = this.peek();
            if (tok2.kind === "op" && tok2.value === ",") {
              this.next();
              args.push(this.parseExpr());
            } else {
              break;
            }
          }
        }
        this.expectOp(")");
        this.leave();
        this.count();
        this.call();
        validateCall(name, args.length, tok.column);
        return { kind: "call", name, args };
      }
      // bare identifier (variable or constant)
      this.count();
      if (VARIABLES.has(name) || name in CONSTANTS) {
        return { kind: "ident", name };
      }
      throw new GeometryError(`expr: unknown identifier '${name}' at column ${tok.column}`);
    }
    if (tok.kind === "op" && tok.value === "(") {
      this.next();
      this.enter();
      const node = this.parseExpr();
      this.expectOp(")");
      this.leave();
      this.count();
      return node;
    }
    if (tok.kind === "eof") {
      throw new GeometryError(`expr: unexpected end of expression at column ${tok.column}`);
    }
    throw new GeometryError(`expr: unexpected token '${tok.value}' at column ${tok.column}`);
  }
}

// --- validation of calls ────────────────────────────────────────────────────

//: Function name -> (arg count, kind) — "exact" for fixed-arity, "atLeast" for variadic.
const FUNCTIONS: Record<string, { count: number; kind: "exact" | "atLeast" }> = {
  sin: { count: 1, kind: "exact" }, cos: { count: 1, kind: "exact" }, tan: { count: 1, kind: "exact" },
  asin: { count: 1, kind: "exact" }, acos: { count: 1, kind: "exact" }, atan: { count: 1, kind: "exact" },
  atan2: { count: 2, kind: "exact" }, abs: { count: 1, kind: "exact" }, sqrt: { count: 1, kind: "exact" },
  exp: { count: 1, kind: "exact" }, ln: { count: 1, kind: "exact" }, log10: { count: 1, kind: "exact" },
  pow: { count: 2, kind: "exact" }, hypot: { count: 2, kind: "exact" },
  floor: { count: 1, kind: "exact" }, ceil: { count: 1, kind: "exact" }, round: { count: 1, kind: "exact" },
  sign: { count: 1, kind: "exact" }, mod: { count: 2, kind: "exact" }, clamp: { count: 3, kind: "exact" },
  min: { count: 2, kind: "atLeast" }, max: { count: 2, kind: "atLeast" },
};

function validateCall(name: string, argCount: number, column: number): void {
  const spec = FUNCTIONS[name];
  if (!spec) {
    const known = Object.keys(FUNCTIONS).sort();
    throw new GeometryError(
      `expr: unknown function '${name}' at column ${column} (expected one of ${known.join(", ")})`,
    );
  }
  if (spec.kind === "exact" && argCount !== spec.count) {
    throw new GeometryError(`expr: '${name}' expects ${spec.count} argument(s), got ${argCount} at column ${column}`);
  }
  if (spec.kind === "atLeast" && argCount < spec.count) {
    throw new GeometryError(`expr: '${name}' expects at least ${spec.count} arguments, got ${argCount} at column ${column}`);
  }
}

export function parse(source: string): ExprNode {
  if (typeof source !== "string") {
    throw new GeometryError(`expr: source must be a string, got ${typeof source}`);
  }
  if (!source.trim()) {
    throw new GeometryError("expr: expression must not be empty");
  }
  const tokens = tokenize(source);
  const parser = new Parser(tokens);
  const node = parser.parseExpr();
  const tok = parser.peek();
  if (tok.kind === "eof") return node;
  throw new GeometryError(`expr: unexpected token '${tok.value}' at column ${tok.column}`);
}

// --- evaluation ─────────────────────────────────────────────────────────────

const FUNCTIONS_EVAL: Record<string, (...args: number[]) => number> = {
  sin: (x) => Math.sin(x),
  cos: (x) => Math.cos(x),
  tan: (x) => Math.tan(x),
  asin: (x) => Math.asin(x),
  acos: (x) => Math.acos(x),
  atan: (x) => Math.atan(x),
  atan2: (y, x) => Math.atan2(y, x),
  abs: (x) => Math.abs(x),
  sqrt: (x) => Math.sqrt(x),
  exp: (x) => Math.exp(x),
  ln: (x) => Math.log(x),
  log10: (x) => Math.log10(x),
  pow: (a, b) => Math.pow(a, b),
  floor: (x) => Math.floor(x),
  ceil: (x) => Math.ceil(x),
  round: (x) => Math.sign(x) * Math.floor(Math.abs(x) + 0.5),
  sign: (x) => (x > 0 ? 1 : x < 0 ? -1 : 0),
  mod: (a, b) => {
    if (b === 0) throw new GeometryError("expr: mod by zero");
    return a - b * Math.floor(a / b);
  },
  hypot: (x, y) => Math.hypot(x, y),
  min: (...args) => Math.min(...args),
  max: (...args) => Math.max(...args),
  clamp: (x, lo, hi) => {
    if (lo > hi) throw new GeometryError("expr: clamp(lo > hi)");
    return Math.min(Math.max(x, lo), hi);
  },
};

function requireFiniteEnv(env: Record<string, unknown>): void {
  for (const name of ["theta", "u", "t", "z"]) {
    const v = env[name];
    if (v === undefined || v === null) continue;
    if (typeof v !== "number" || Number.isNaN(v) || !Number.isFinite(v)) {
      throw new GeometryError(`expr: variable '${name}' must be a finite number, got ${String(v)}`);
    }
  }
}

export function evaluate(node: ExprNode, env: Record<string, unknown>): number {
  requireFiniteEnv(env);
  const e = {
    theta: Number(env.theta ?? 0.0),
    u: Number(env.u ?? 0.0),
    t: Number(env.t ?? 0.0),
    z: Number(env.z ?? 0.0),
  };
  return evalNode(node, e);
}

function evalNode(node: ExprNode, env: { theta: number; u: number; t: number; z: number }): number {
  if (node.kind === "number") return node.value;
  if (node.kind === "ident") {
    if (node.name in CONSTANTS) return CONSTANTS[node.name];
    if (VARIABLES.has(node.name)) return env[node.name as keyof typeof env];
    throw new GeometryError(`expr: unknown identifier '${node.name}'`);
  }
  if (node.kind === "unary") {
    const v = evalNode(node.operand, env);
    if (!Number.isFinite(v)) throw new GeometryError("expr: non-finite value in expression");
    return -v;
  }
  if (node.kind === "binary") {
    const left = evalNode(node.left, env);
    const right = evalNode(node.right, env);
    let v: number;
    if (node.op === "+") v = left + right;
    else if (node.op === "-") v = left - right;
    else if (node.op === "*") v = left * right;
    else if (node.op === "/") {
      if (right === 0.0) throw new GeometryError("expr: division by zero");
      v = left / right;
    } else if (node.op === "^") v = Math.pow(left, right);
    else throw new GeometryError(`expr: unknown operator '${node.op}'`);
    if (!Number.isFinite(v)) throw new GeometryError("expr: non-finite value in expression");
    return v;
  }
  if (node.kind === "call") {
    const args = node.args.map((a) => evalNode(a, env));
    const fn = FUNCTIONS_EVAL[node.name];
    if (!fn) throw new GeometryError(`expr: unknown function '${node.name}'`);
    let v: number;
    try {
      v = fn(...args);
    } catch (err) {
      if (err instanceof GeometryError) throw err;
      throw new GeometryError(`expr: '${node.name}' failed: ${err instanceof Error ? err.message : String(err)}`);
    }
    if (!Number.isFinite(v)) throw new GeometryError(`expr: '${node.name}' produced a non-finite value`);
    return v;
  }
  throw new GeometryError(`expr: unknown AST node kind`);
}

/** Compiled expression: parse once, evaluate many times. */
export class Expr {
  readonly source: string;
  readonly tree: ExprNode;

  constructor(source: string) {
    this.source = source;
    this.tree = parse(source);
  }

  eval(env: Record<string, unknown>): number {
    return evaluate(this.tree, env);
  }

  toString(): string {
    return `<Expr ${JSON.stringify(this.source)}>`;
  }
}
