/**
 * AgentControls — Unit Tests
 * Validates: Requirements R4.1, R4.2, R4.3, R4.4, R4.5, R4.6
 * Design: Components and Interfaces / AgentControls, Correctness Properties 3, 4
 */

import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createAgentControls } from './AgentControls.js';

describe('AgentControls', () => {
  let container;
  let onSubmit;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    onSubmit = vi.fn();
  });

  afterEach(() => {
    container.remove();
  });

  function mount(opts = {}) {
    return createAgentControls(container, {
      onSubmit,
      ...opts,
    });
  }

  describe('Rendering (R4.1)', () => {
    it('renders a mic button', () => {
      mount();
      const mic = container.querySelector('.agent-controls__mic');
      expect(mic).not.toBeNull();
      expect(mic.getAttribute('aria-label')).toContain('Voice input');
    });

    it('renders a text input', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      expect(input).not.toBeNull();
      expect(input.placeholder).toContain('avoid motorways');
    });

    it('labels the assistant as a secondary tool', () => {
      mount();
      const label = container.querySelector('.agent-controls__section-label');
      expect(label).not.toBeNull();
      expect(label.textContent).toBe('Ask the assistant');
    });

    it('renders a send button', () => {
      mount();
      const send = container.querySelector('.agent-controls__send');
      expect(send).not.toBeNull();
      expect(send.getAttribute('aria-label')).toBe('Send message');
    });

    it('renders no legacy suggested-prompt chips (R2.1)', () => {
      mount();
      const prompts = container.querySelectorAll('.agent-controls__prompt-btn');
      expect(prompts.length).toBe(0);
    });
  });

  describe('Reasoning box', () => {
    it('is hidden until reasoning is shown', () => {
      mount();
      const box = container.querySelector('.agent-controls__reasoning');
      expect(box).not.toBeNull();
      expect(box.hidden).toBe(true);
    });

    it('showReasoning displays the text and reveals the box', () => {
      const controls = mount();
      controls.showReasoning('Routed via the river road for the views.');
      const box = container.querySelector('.agent-controls__reasoning');
      expect(box.hidden).toBe(false);
      expect(box.querySelector('.agent-controls__reasoning-text').textContent)
        .toBe('Routed via the river road for the views.');
    });

    it('showReasoning with empty text clears and hides the box', () => {
      const controls = mount();
      controls.showReasoning('something');
      controls.showReasoning('');
      const box = container.querySelector('.agent-controls__reasoning');
      expect(box.hidden).toBe(true);
      expect(box.querySelector('.agent-controls__reasoning-text').textContent).toBe('');
    });

    it('clearReasoning hides the box', () => {
      const controls = mount();
      controls.showReasoning('something');
      controls.clearReasoning();
      expect(container.querySelector('.agent-controls__reasoning').hidden).toBe(true);
    });
  });

  describe('Text submit emits conversation turn (R4.4)', () => {
    it('clicking send emits the text to onSubmit', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const send = container.querySelector('.agent-controls__send');
      input.value = 'Take me to the coast';
      send.click();
      expect(onSubmit).toHaveBeenCalledWith('Take me to the coast');
    });

    it('pressing Enter submits the text', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      input.value = 'Scenic route please';
      input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
      expect(onSubmit).toHaveBeenCalledWith('Scenic route please');
    });

    it('does not submit empty text', () => {
      mount();
      const send = container.querySelector('.agent-controls__send');
      send.click();
      expect(onSubmit).not.toHaveBeenCalled();
    });

    it('does not submit whitespace-only text', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      input.value = '   ';
      const send = container.querySelector('.agent-controls__send');
      send.click();
      expect(onSubmit).not.toHaveBeenCalled();
    });

    it('clears the text box after submit', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      input.value = 'Hello';
      const send = container.querySelector('.agent-controls__send');
      send.click();
      expect(input.value).toBe('');
    });

    it('trims whitespace from submitted text', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      input.value = '  scenic route  ';
      const send = container.querySelector('.agent-controls__send');
      send.click();
      expect(onSubmit).toHaveBeenCalledWith('scenic route');
    });
  });

  describe('Voice capture unavailable — mic disabled (R4.3, Property 5)', () => {
    // jsdom does not have SpeechRecognition, so mic should be disabled by default

    it('disables the mic button when SpeechRecognition is unavailable', () => {
      mount();
      const mic = container.querySelector('.agent-controls__mic');
      expect(mic.disabled).toBe(true);
    });

    it('applies disabled visual class when speech unavailable', () => {
      mount();
      const mic = container.querySelector('.agent-controls__mic');
      expect(mic.classList.contains('agent-controls__mic--disabled')).toBe(true);
    });

    it('sets aria-label to indicate unavailability', () => {
      mount();
      const mic = container.querySelector('.agent-controls__mic');
      expect(mic.getAttribute('aria-label')).toBe('Voice input unavailable');
    });

    it('text input remains fully functional when mic is disabled', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      input.value = 'Test text';
      const send = container.querySelector('.agent-controls__send');
      send.click();
      expect(onSubmit).toHaveBeenCalledWith('Test text');
    });
  });

  describe('Voice/text mutual exclusivity (R4.3, Property 4)', () => {
    // Since jsdom doesn't have SpeechRecognition, we test the mode logic
    // by simulating the SpeechRecognition API

    let mockRecognition;

    beforeEach(() => {
      mockRecognition = {
        continuous: false,
        interimResults: false,
        onresult: null,
        onerror: null,
        onend: null,
        start: vi.fn(),
        abort: vi.fn(),
        stop: vi.fn(),
      };

      // Mock SpeechRecognition on window
      window.SpeechRecognition = vi.fn(() => mockRecognition);
    });

    afterEach(() => {
      delete window.SpeechRecognition;
    });

    it('activating mic while text is present retains the text and starts capture', () => {
      const controls = mount();
      const input = container.querySelector('.agent-controls__text-input');
      const mic = container.querySelector('.agent-controls__mic');

      input.value = 'existing text';
      mic.click();

      expect(mockRecognition.start).toHaveBeenCalled();
      expect(mic.classList.contains('agent-controls__mic--active')).toBe(true);
      // Text is retained (will be restored if capture cancelled)
    });

    it('text input is set to readonly during voice capture', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const mic = container.querySelector('.agent-controls__mic');

      input.value = 'some text';
      mic.click();

      expect(input.hasAttribute('readonly')).toBe(true);
    });

    it('typing while voice is active cancels capture and enters text mode', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const mic = container.querySelector('.agent-controls__mic');

      mic.click(); // Start voice
      expect(mockRecognition.start).toHaveBeenCalled();

      // Simulate typing (remove readonly first to simulate browser behavior)
      input.removeAttribute('readonly');
      input.value = 'typed text';
      input.dispatchEvent(new Event('input', { bubbles: true }));

      expect(mockRecognition.abort).toHaveBeenCalled();
      expect(mic.classList.contains('agent-controls__mic--active')).toBe(false);
    });

    it('voice capture completion is ignored if text mode is already active', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const mic = container.querySelector('.agent-controls__mic');

      mic.click(); // Start voice

      // Simulate user typing (switches to text mode)
      input.removeAttribute('readonly');
      input.value = 'user typed';
      input.dispatchEvent(new Event('input', { bubbles: true }));

      // Now simulate voice result arriving after mode switch
      const resultEvent = {
        results: [
          [{ transcript: 'voice result' }],
        ],
      };
      Object.defineProperty(resultEvent, 'results', {
        value: { 0: [{ transcript: 'voice result' }], length: 1 },
      });
      mockRecognition.onresult(resultEvent);

      // Text should still be what user typed, not the voice result
      expect(input.value).toBe('user typed');
    });

    it('toggling mic off restores retained text', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const mic = container.querySelector('.agent-controls__mic');

      input.value = 'my text';
      mic.click(); // Start voice (retains 'my text')
      mic.click(); // Toggle off

      expect(input.value).toBe('my text');
      expect(mic.classList.contains('agent-controls__mic--active')).toBe(false);
    });

    it('voice result places transcript into text box', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const mic = container.querySelector('.agent-controls__mic');

      mic.click(); // Start voice

      // Simulate successful voice result
      const resultEvent = {
        results: { 0: [{ transcript: 'hello world' }], length: 1 },
      };
      mockRecognition.onresult(resultEvent);

      expect(input.value).toBe('hello world');
      expect(mic.classList.contains('agent-controls__mic--active')).toBe(false);
    });
  });

  describe('Reply surface visibility (R4.5, Property 8)', () => {
    it('reply surface is hidden before any submission', () => {
      mount();
      const surface = container.querySelector('.agent-controls__reply-surface');
      expect(surface.hidden).toBe(true);
    });

    it('reply surface becomes visible after first submission', () => {
      mount();
      const input = container.querySelector('.agent-controls__text-input');
      const send = container.querySelector('.agent-controls__send');

      input.value = 'Hello';
      send.click();

      const surface = container.querySelector('.agent-controls__reply-surface');
      expect(surface.hidden).toBe(false);
    });

    it('showQuestions renders questions in the reply surface', () => {
      const controls = mount();
      const input = container.querySelector('.agent-controls__text-input');
      const send = container.querySelector('.agent-controls__send');

      // Must submit first
      input.value = 'Hello';
      send.click();

      controls.showQuestions(['Where would you like to go?', 'Do you prefer scenic routes?']);

      const questions = container.querySelectorAll('.agent-controls__question');
      expect(questions.length).toBe(2);
      expect(questions[0].textContent).toBe('Where would you like to go?');
      expect(questions[1].textContent).toBe('Do you prefer scenic routes?');
    });

    it('showQuestions does nothing if no turn has been submitted', () => {
      const controls = mount();
      controls.showQuestions(['Should not appear']);

      const questions = container.querySelectorAll('.agent-controls__question');
      expect(questions.length).toBe(0);
    });

    it('resetSession hides the reply surface', () => {
      const controls = mount();
      const input = container.querySelector('.agent-controls__text-input');
      const send = container.querySelector('.agent-controls__send');

      input.value = 'Hello';
      send.click();

      controls.showQuestions(['A question?']);
      controls.resetSession();

      const surface = container.querySelector('.agent-controls__reply-surface');
      expect(surface.hidden).toBe(true);
      expect(surface.innerHTML).toBe('');
    });

    it('after resetSession, showQuestions does nothing until next submit', () => {
      const controls = mount();
      const input = container.querySelector('.agent-controls__text-input');
      const send = container.querySelector('.agent-controls__send');

      input.value = 'Hello';
      send.click();
      controls.resetSession();

      controls.showQuestions(['Should not appear']);
      const questions = container.querySelectorAll('.agent-controls__question');
      expect(questions.length).toBe(0);
    });

    it('showQuestions with empty array clears the surface', () => {
      const controls = mount();
      const input = container.querySelector('.agent-controls__text-input');
      const send = container.querySelector('.agent-controls__send');

      input.value = 'Hello';
      send.click();
      controls.showQuestions(['A question?']);
      controls.showQuestions([]);

      const questions = container.querySelectorAll('.agent-controls__question');
      expect(questions.length).toBe(0);
    });
  });

  describe('Destroy', () => {
    it('removes the component from the DOM', () => {
      const controls = mount();
      expect(container.querySelector('.agent-controls')).not.toBeNull();
      controls.destroy();
      expect(container.querySelector('.agent-controls')).toBeNull();
    });
  });
});

describe('AgentControls — intent suggestions integration (R2.1, R2.2)', () => {
  let container;
  let intentContainer;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    intentContainer = document.createElement('div');
    intentContainer.className = 'intent-suggestions-slot';
  });

  afterEach(() => {
    container.remove();
  });

  function mount() {
    return createAgentControls(container, {
      onSubmit: vi.fn(),
      intentSuggestionsContainer: intentContainer,
    });
  }

  it('mounts the intent container hidden (no route yet) and never renders legacy prompts', () => {
    mount();
    expect(intentContainer.hidden).toBe(true);
    expect(container.contains(intentContainer)).toBe(true);
    expect(container.querySelectorAll('.agent-controls__prompt-btn').length).toBe(0);
  });

  it('showIntentSuggestions reveals the reshape chips', () => {
    const controls = mount();
    controls.showIntentSuggestions();
    expect(intentContainer.hidden).toBe(false);
  });

  it('hideIntentSuggestions hides the reshape chips', () => {
    const controls = mount();
    controls.showIntentSuggestions();
    controls.hideIntentSuggestions();
    expect(intentContainer.hidden).toBe(true);
  });

  it('is a no-op when no intent container is provided', () => {
    const controls = createAgentControls(container, { onSubmit: vi.fn() });
    expect(() => {
      controls.showIntentSuggestions();
      controls.hideIntentSuggestions();
    }).not.toThrow();
  });
});
