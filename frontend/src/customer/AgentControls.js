/**
 * AgentControls — Mic button, text box, suggested-prompt buttons.
 * Voice capture and text input are mutually exclusive modes.
 * Renders agent clarifying questions in a reply surface (visible only
 * after the driver submits at least one conversation turn).
 *
 * Requirements: R4.1, R4.2, R4.3, R4.4, R4.5, R4.6
 */

/**
 * @typedef {'idle' | 'text' | 'voice'} InputMode
 *
 * @typedef {Object} AgentControlsOptions
 * @property {(text: string) => void} onSubmit - Emits a conversation turn to the routing layer
 * @property {HTMLElement} [intentSuggestionsContainer] - Container for the IntentSuggestionsBar; shown when a route exists
 *
 * @typedef {Object} AgentControlsInstance
 * @property {(questions: string[]) => void} showQuestions - Display agent clarifying questions
 * @property {(text: string) => void} showReasoning - Display the agent's short reasoning under the input
 * @property {() => void} clearReasoning - Hide the reasoning box
 * @property {() => void} showIntentSuggestions - Show the reshape chips
 * @property {() => void} hideIntentSuggestions - Hide the reshape chips
 * @property {() => void} resetSession - Reset reply surface visibility
 * @property {() => void} destroy - Remove the component from the DOM
 */

/**
 * Creates and mounts AgentControls into the given container.
 *
 * @param {HTMLElement} container - The element to mount into.
 * @param {AgentControlsOptions} options
 * @returns {AgentControlsInstance}
 */
export function createAgentControls(container, options) {
  const { onSubmit, intentSuggestionsContainer } = options;

  /** @type {InputMode} */
  let mode = 'idle';
  let hasSubmitted = false;
  let retainedText = '';
  let recognition = null;
  let transcript = '';

  const speechAvailable = typeof window !== 'undefined' &&
    ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window);

  // --- DOM structure ---
  const wrapper = document.createElement('div');
  wrapper.className = 'agent-controls';
  wrapper.setAttribute('aria-label', 'Agent interaction');

  // Intent suggestions slot — the reshape chips. Shown at the top of this block
  // once a route exists; hidden otherwise (R2.2, R2.3).
  if (intentSuggestionsContainer) {
    intentSuggestionsContainer.hidden = true;
    wrapper.appendChild(intentSuggestionsContainer);
  }

  // Secondary section label — frames the input as an optional refinement tool.
  const assistantLabel = document.createElement('p');
  assistantLabel.className = 'agent-controls__section-label';
  assistantLabel.textContent = 'Ask the assistant';
  wrapper.appendChild(assistantLabel);

  // Input row: mic + text box + send
  const inputRow = document.createElement('div');
  inputRow.className = 'agent-controls__input-row';

  // Mic button
  const micBtn = document.createElement('button');
  micBtn.type = 'button';
  micBtn.className = 'agent-controls__mic';
  micBtn.setAttribute('aria-label', 'Voice input');
  micBtn.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>';

  if (!speechAvailable) {
    micBtn.disabled = true;
    micBtn.classList.add('agent-controls__mic--disabled');
    micBtn.setAttribute('aria-label', 'Voice input unavailable');
  }

  micBtn.addEventListener('click', handleMicClick);

  // Text input
  const textInput = document.createElement('input');
  textInput.type = 'text';
  textInput.className = 'agent-controls__text-input';
  textInput.placeholder = 'e.g. “avoid motorways” or “somewhere greener”';
  textInput.setAttribute('aria-label', 'Text input for agent');
  textInput.addEventListener('input', handleTextInput);
  textInput.addEventListener('keydown', handleKeyDown);

  // Send button
  const sendBtn = document.createElement('button');
  sendBtn.type = 'button';
  sendBtn.className = 'agent-controls__send';
  sendBtn.setAttribute('aria-label', 'Send message');
  sendBtn.textContent = '→';
  sendBtn.addEventListener('click', handleSend);

  inputRow.appendChild(micBtn);
  inputRow.appendChild(textInput);
  inputRow.appendChild(sendBtn);
  wrapper.appendChild(inputRow);

  // Reasoning box — the agent's short explanation of the current route, shown
  // directly under the prompt input. Hidden until a route returns one.
  const reasoningBox = document.createElement('div');
  reasoningBox.className = 'agent-controls__reasoning';
  reasoningBox.setAttribute('aria-live', 'polite');
  reasoningBox.hidden = true;

  const reasoningLabel = document.createElement('p');
  reasoningLabel.className = 'agent-controls__reasoning-label';
  reasoningLabel.textContent = 'Why this route';

  const reasoningText = document.createElement('p');
  reasoningText.className = 'agent-controls__reasoning-text';

  reasoningBox.appendChild(reasoningLabel);
  reasoningBox.appendChild(reasoningText);
  wrapper.appendChild(reasoningBox);

  // Reply surface (hidden until first submit)
  const replySurface = document.createElement('div');
  replySurface.className = 'agent-controls__reply-surface';
  replySurface.setAttribute('aria-label', 'Agent questions');
  replySurface.setAttribute('aria-live', 'polite');
  replySurface.hidden = true;
  wrapper.appendChild(replySurface);

  // Mount
  container.appendChild(wrapper);

  // --- Mode management ---

  function enterTextMode() {
    if (mode === 'voice') {
      cancelVoiceCapture();
    }
    mode = 'text';
    micBtn.classList.remove('agent-controls__mic--active');
    textInput.removeAttribute('readonly');
  }

  function enterVoiceMode() {
    retainedText = textInput.value;
    mode = 'voice';
    textInput.setAttribute('readonly', '');
    micBtn.classList.add('agent-controls__mic--active');
    startVoiceCapture();
  }

  function enterIdleMode() {
    mode = 'idle';
    micBtn.classList.remove('agent-controls__mic--active');
    textInput.removeAttribute('readonly');
  }

  // --- Voice capture ---

  function startVoiceCapture() {
    if (!speechAvailable) return;

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = false;
    transcript = '';

    recognition.onresult = (event) => {
      if (mode !== 'voice') {
        // Text mode is already active — ignore completion
        return;
      }
      const result = event.results[event.results.length - 1];
      transcript = result[0].transcript;
      textInput.value = transcript;
      enterTextMode();
      textInput.focus();
    };

    recognition.onerror = () => {
      if (mode === 'voice') {
        // Restore retained text on error
        textInput.value = retainedText;
        enterIdleMode();
      }
    };

    recognition.onend = () => {
      if (mode === 'voice') {
        // Capture ended without result — restore text
        textInput.value = retainedText;
        enterIdleMode();
      }
    };

    recognition.start();
  }

  function cancelVoiceCapture() {
    if (recognition) {
      try {
        recognition.abort();
      } catch (_) { /* ignore */ }
      recognition = null;
    }
    // Place any accumulated transcript into the text box
    if (transcript) {
      textInput.value = transcript;
    } else {
      textInput.value = retainedText;
    }
    transcript = '';
  }

  // --- Event handlers ---

  function handleMicClick() {
    if (!speechAvailable) return;

    if (mode === 'voice') {
      // Toggle off — cancel capture, restore text
      cancelVoiceCapture();
      enterIdleMode();
    } else {
      // Activate voice mode (pauses text input, retains text)
      enterVoiceMode();
    }
  }

  function handleTextInput() {
    if (mode === 'voice') {
      // Typing while voice is active: cancel capture, enter text mode
      // The transcript gets placed into the box by cancelVoiceCapture,
      // but user is typing so we let their input stand
      const currentValue = textInput.value;
      cancelVoiceCapture();
      textInput.value = currentValue;
      mode = 'text';
      micBtn.classList.remove('agent-controls__mic--active');
      textInput.removeAttribute('readonly');
    } else if (mode === 'idle') {
      mode = 'text';
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleSend();
    }
  }

  function handleSend() {
    const text = textInput.value.trim();
    if (!text) return;

    hasSubmitted = true;
    replySurface.hidden = false;

    onSubmit(text);

    textInput.value = '';
    enterIdleMode();
  }

  // --- Public API ---

  /**
   * Display agent clarifying questions in the reply surface.
   * Only questions are rendered; non-question prose is ignored.
   * @param {string[]} questions
   */
  function showQuestions(questions) {
    if (!hasSubmitted) return; // Don't show if no turn submitted yet
    if (!questions || questions.length === 0) {
      replySurface.innerHTML = '';
      return;
    }

    replySurface.innerHTML = '';
    questions.forEach((q) => {
      const p = document.createElement('p');
      p.className = 'agent-controls__question';
      p.textContent = q;
      replySurface.appendChild(p);
    });
    replySurface.hidden = false;
  }

  /**
   * Display the agent's short reasoning under the prompt input.
   * @param {string} text
   */
  function showReasoning(text) {
    const trimmed = (text || '').trim();
    if (!trimmed) {
      clearReasoning();
      return;
    }
    reasoningText.textContent = trimmed;
    reasoningBox.hidden = false;
  }

  /** Hide the reasoning box and clear its text. */
  function clearReasoning() {
    reasoningText.textContent = '';
    reasoningBox.hidden = true;
  }

  /**
   * Show the reshape chips (a route now exists). (R2.2)
   */
  function showIntentSuggestions() {
    if (!intentSuggestionsContainer) return;
    intentSuggestionsContainer.hidden = false;
  }

  /**
   * Hide the reshape chips (no route). (R2.3)
   */
  function hideIntentSuggestions() {
    if (!intentSuggestionsContainer) return;
    intentSuggestionsContainer.hidden = true;
  }

  /**
   * Reset the session — hides the reply surface.
   */
  function resetSession() {
    hasSubmitted = false;
    replySurface.hidden = true;
    replySurface.innerHTML = '';
    clearReasoning();
    textInput.value = '';
    enterIdleMode();
  }

  function destroy() {
    if (recognition) {
      try { recognition.abort(); } catch (_) { /* ignore */ }
    }
    micBtn.removeEventListener('click', handleMicClick);
    textInput.removeEventListener('input', handleTextInput);
    textInput.removeEventListener('keydown', handleKeyDown);
    sendBtn.removeEventListener('click', handleSend);
    wrapper.remove();
  }

  return {
    showQuestions,
    showReasoning,
    clearReasoning,
    showIntentSuggestions,
    hideIntentSuggestions,
    resetSession,
    destroy,
  };
}
