import { describe, it, expect } from 'vitest';
import { CameraWorkbenchClient } from './camera/index.js';

describe('CameraWorkbenchClient', () => {
  it('initializes with default workbench URL', () => {
    const client = new CameraWorkbenchClient();
    expect(client).toBeDefined();
  });
});
