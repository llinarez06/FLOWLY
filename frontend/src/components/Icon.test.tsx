import { render } from '@testing-library/react';
import { test, expect } from 'vitest';
import { Icon } from './Icon';

test('Icon renders an inline lucide svg with the ico class', () => {
  const { container } = render(<Icon name="file-text" />);
  const svg = container.querySelector('svg.ico');
  expect(svg).toBeTruthy();
  expect(svg?.getAttribute('viewBox')).toBe('0 0 24 24');
  expect(svg?.getAttribute('aria-hidden')).toBe('true');
});
