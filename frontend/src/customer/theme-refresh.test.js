/**
 * Static configuration tests for the UI refresh.
 *
 * Parses theme.css and customer.html and asserts the font, color, and radius
 * tokens match the spec (Requirements 1, 3, 6). These are fixed-string assertions,
 * so example-based tests are the right tool.
 */

import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const themeCss = readFileSync(resolve(here, 'theme.css'), 'utf8');
const customerHtml = readFileSync(resolve(here, '../../customer.html'), 'utf8');

/** Extract a `--token: value;` from the :root block. */
function token(name) {
  const m = themeCss.match(new RegExp(`${name}\\s*:\\s*([^;]+);`));
  return m ? m[1].trim() : null;
}

describe('Typography tokens (R1)', () => {
  it('uses DM Sans as the primary family for both font tokens', () => {
    expect(token('--font-display')).toMatch(/^'DM Sans'/);
    expect(token('--font-body')).toMatch(/^'DM Sans'/);
  });

  it('has no serif fonts in either font stack', () => {
    const stacks = `${token('--font-display')} ${token('--font-body')}`.toLowerCase();
    // Strip the legitimate `sans-serif` keyword, then ensure no `serif` remains.
    const withoutSans = stacks.replace(/sans-serif/g, '');
    expect(withoutSans).not.toContain('serif');
    expect(stacks).not.toContain('playfair');
    expect(stacks).not.toContain('georgia');
  });

  it('keeps display and body as separate tokens, wired to the shorthands', () => {
    expect(token('--font-display')).not.toBeNull();
    expect(token('--font-body')).not.toBeNull();
    for (const t of ['--text-display-lg', '--text-display-md', '--text-display-sm']) {
      expect(token(t)).toContain('var(--font-display)');
    }
    for (const t of ['--text-body-lg', '--text-body-md', '--text-body-sm', '--text-body-xs']) {
      expect(token(t)).toContain('var(--font-body)');
    }
  });
});

describe('Google Fonts link (R1.4)', () => {
  it('loads DM Sans with weights 300–700 and not Playfair Display', () => {
    expect(customerHtml).toContain('family=DM+Sans:wght@300;400;500;600;700');
    expect(customerHtml).not.toContain('Playfair');
  });
});

describe('Color tokens — light + indigo (R3)', () => {
  it('uses an indigo accent', () => {
    expect(token('--color-accent').toLowerCase()).toBe('#4f46e5');
  });

  it('uses light surfaces and near-black text', () => {
    expect(token('--color-surface').toLowerCase()).toBe('#ffffff');
    expect(token('--color-text-primary').toLowerCase()).toBe('#1b1830');
  });

  it('keeps the error color distinct from the accent', () => {
    expect(token('--color-error')).not.toBe(token('--color-accent'));
  });
});

describe('Radius tokens — squared off (R6.1)', () => {
  it('sets every radius token to 0', () => {
    expect(token('--radius-sm')).toBe('0');
    expect(token('--radius-md')).toBe('0');
    expect(token('--radius-lg')).toBe('0');
  });
});

describe('Map — always visible + teal route (R3.4, R4.2)', () => {
  const mapViewCss = readFileSync(resolve(here, 'map-view.css'), 'utf8');
  const mapAdapterJs = readFileSync(resolve(here, 'mapAdapter.js'), 'utf8');
  const mapViewJs = readFileSync(resolve(here, 'MapView.js'), 'utf8');

  it('does not opaquely cover the map with the empty state', () => {
    const block = mapViewCss.match(/\.map-view__empty-state\s*\{([^}]*)\}/);
    expect(block).not.toBeNull();
    const rules = block[1];
    // No full-bleed inset:0, and the background is semi-transparent (not the
    // opaque base color), so the map tiles stay visible.
    expect(rules).not.toMatch(/inset\s*:\s*0/);
    expect(rules).toMatch(/background:\s*rgba\(/);
  });

  it('renders the route line in the indigo accent with a non-white casing', () => {
    expect(mapAdapterJs).toContain("color = '#4f46e5'");
    expect(mapViewJs).toContain("color: '#4f46e5'");
    // Casing is the soft dark halo, not the washed-out white it replaced.
    expect(mapAdapterJs).not.toMatch(/line-color':\s*'#ffffff'/);
  });
});
