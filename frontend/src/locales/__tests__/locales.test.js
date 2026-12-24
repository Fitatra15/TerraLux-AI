import { describe, expect, it } from 'vitest';

import i18n from '../../i18n.js';
import en from '../en.json';

describe('English-only i18n configuration', () => {
  it('loads English as the sole supported language', () => {
    expect(i18n.options.fallbackLng).toContain('en');
    expect(i18n.options.supportedLngs).toContain('en');
    expect(i18n.options.supportedLngs).not.toContain('fr');
  });

  it('provides the core UI namespaces used by the SPA', () => {
    for (const namespace of ['nav', 'actions', 'status', 'portfolio', 'passport']) {
      expect(en[namespace], `missing locale namespace ${namespace}`).toBeDefined();
      expect(Object.keys(en[namespace]).length).toBeGreaterThan(0);
    }
  });
});
