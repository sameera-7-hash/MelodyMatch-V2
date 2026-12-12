const STEPS = [
  ["🎙", "Your hum", "The browser records raw audio and sends it as a WAV file."],
  ["〰", "Pitch track", "YIN finds the note you are humming every 10 ms and turns it into semitones."],
  ["↔", "Shape match", "Dynamic time warping lines your tune up against every song, in any key and at any speed."],
  ["🏆", "Ranking", "Songs with the smallest pitch error come first. Weak matches are rejected."],
];

export default function HowItWorks() {
  return (
    <details className="card how">
      <summary>How does it work?</summary>
      <ol className="steps">
        {STEPS.map(([icon, title, text]) => (
          <li key={title}>
            <span className="step-icon" aria-hidden="true">{icon}</span>
            <div>
              <strong>{title}</strong>
              <p>{text}</p>
            </div>
          </li>
        ))}
      </ol>
    </details>
  );
}
