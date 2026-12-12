// Page shell: recording, upload and search state for the MelodyMatch V2 web app.

import { useEffect, useRef, useState } from "react";
import HeroRecorder from "./components/HeroRecorder";
import MelodyNav from "./components/MelodyNav";
import { HeroScore } from "./components/MusicArt";
import MatchReasoningBoard from "./components/MatchReasoningBoard";
import { MatchResults, MelodyAnalysis, MelodyDNA, MelodyLab, MelodyPipeline } from "./components/StorySections";
import { getHealth, searchMelody } from "./lib/melodyApi";
import { startWavRecording } from "./lib/wavRecorder";

const RECORDING_LIMIT = 20;

export default function App() {
  const [isDarkMode, setIsDarkMode] = useState(() => document.documentElement.dataset.theme !== "light");
  const [isRecording, setIsRecording] = useState(false);
  const [audioBlob, setAudioBlob] = useState(null);
  const [audioUrl, setAudioUrl] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [matches, setMatches] = useState([]);
  const [aiInsights, setAiInsights] = useState("");
  const [response, setResponse] = useState(null); // last full /api/match-melody response from V2
  const [error, setError] = useState("");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [inputVolume, setInputVolume] = useState(0);
  const [selectedSong, setSelectedSong] = useState(null);
  const [catalogSize, setCatalogSize] = useState(null);
  const recorderRef = useRef(null);
  const audioContextRef = useRef(null);
  const analyserRef = useRef(null);
  const canvasRef = useRef(null);
  const audioRef = useRef(null);
  const volumeFrameRef = useRef(null);
  const insightRequestRef = useRef(0);

  useEffect(() => {
    getHealth().then((health) => setCatalogSize(health.songs)).catch(() => setCatalogSize(null));
  }, []);

  useEffect(() => {
    const theme = isDarkMode ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("melodymatch-theme", theme);
  }, [isDarkMode]);

  const startRecording = async () => {
    insightRequestRef.current += 1;
    setError(""); setMatches([]); setAiInsights(""); setResponse(null); setAudioBlob(null); setAudioUrl(""); setRecordingSeconds(0); setInputVolume(0);
    try {
      // Records raw samples and encodes WAV in the browser, so the V2 backend needs no ffmpeg.
      const recorder = await startWavRecording();
      recorderRef.current = recorder; audioContextRef.current = recorder.audioContext; analyserRef.current = recorder.analyser;
      setIsRecording(true);
    } catch { setError("Microphone permission denied or unavailable."); }
  };

  const stopRecording = async () => {
    const recorder = recorderRef.current;
    if (!recorder) return;
    recorderRef.current = null;
    setIsRecording(false); setInputVolume(0);
    const { blob } = await recorder.stop();
    recorder.audioContext.close();
    setAudioBlob(blob); setAudioUrl(URL.createObjectURL(blob));
  };

  useEffect(() => {
    if (!isRecording) return undefined;
    const startedAt = Date.now();
    const timer = window.setInterval(() => { const seconds = Math.min(RECORDING_LIMIT, (Date.now() - startedAt) / 1000); setRecordingSeconds(seconds); if (seconds >= RECORDING_LIMIT) stopRecording(); }, 100);
    return () => window.clearInterval(timer);
  }, [isRecording]);

  useEffect(() => {
    if (!isRecording || !analyserRef.current) return undefined;
    const data = new Uint8Array(analyserRef.current.frequencyBinCount); let last = 0;
    const update = () => { analyserRef.current?.getByteFrequencyData(data); const volume = data.reduce((sum, value) => sum + value, 0) / data.length / 255; last += (volume - last) * .22; setInputVolume(last); volumeFrameRef.current = requestAnimationFrame(update); };
    update(); return () => cancelAnimationFrame(volumeFrameRef.current);
  }, [isRecording]);

  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl); }, [audioUrl]);
  useEffect(() => () => { audioContextRef.current?.close(); }, []);

  const searchAudio = async (audio) => {
    if (!audio) return;
    const requestId = ++insightRequestRef.current;
    setIsLoading(true); setError("");
    try {
      const data = await searchMelody(audio);
      if (requestId !== insightRequestRef.current) return; // a newer recording replaced this one
      setResponse(data);
      setMatches(Array.isArray(data.results) ? data.results : []);
      setAiInsights(data.ai_insights || ""); // V2 writes this from the matcher's numbers; no AI call
    } catch (searchError) {
      setError(searchError.message || "Failed to connect to the MelodyMatch backend. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  const submitHumming = () => searchAudio(audioBlob);

  const handleAudioUpload = async (file) => {
    if (!file) return;
    insightRequestRef.current += 1;
    setError("");
    setMatches([]);
    setAiInsights("");
    setResponse(null);
    setAudioBlob(null);
    setAudioUrl("");
    setRecordingSeconds(0);
    const previewUrl = URL.createObjectURL(file);

    try {
      const duration = await new Promise((resolve, reject) => {
        const audio = new Audio();
        audio.preload = "metadata";
        audio.onloadedmetadata = () => resolve(audio.duration);
        audio.onerror = () => reject(new Error("This audio file could not be read."));
        audio.src = previewUrl;
      });

      if (!Number.isFinite(duration) || duration <= 0) {
        throw new Error("This audio file could not be read.");
      }
      if (duration >= RECORDING_LIMIT) {
        throw new Error("Choose an audio file shorter than 20 seconds.");
      }

      setMatches([]);
      setAiInsights("");
      setAudioBlob(file);
      setAudioUrl(previewUrl);
      setRecordingSeconds(duration);
      setInputVolume(0);
      await searchAudio(file);
    } catch (uploadError) {
      URL.revokeObjectURL(previewUrl);
      setError(uploadError.message || "Could not load this audio file.");
    }
  };

  const returnedFeatures = matches[0]?.features || matches[0]?.feature_scores || [];
  const reasoningFeatures = Array.isArray(returnedFeatures) ? returnedFeatures : Object.entries(returnedFeatures).map(([id, value]) => ({ id, score: value }));

  return <div className={`app-shell ${isDarkMode ? "theme-dark" : "theme-light"}`}>
    <a className="skip-link" href="#main-content">Skip to content</a><MelodyNav onToggleTheme={() => setIsDarkMode((current) => !current)} />
    <main id="main-content" className="page-content">
      <section id="discover" className="discover-hero"><div className="intro-block"><h1>Find the song<br /><span>in your head</span></h1><p className="intro-copy">Hum, whistle or sing a few seconds of the tune. MelodyMatch compares its shape with every song in the catalogue, in any key and at any speed.</p><HeroScore /><p className="hero-note">{catalogSize === null ? "Matching by pitch tracking and dynamic time warping, no AI model" : `${catalogSize} songs in the catalogue · matched by pitch tracking and dynamic time warping, no AI model`}</p></div><HeroRecorder maxDuration={RECORDING_LIMIT} isRecording={isRecording} isLoading={isLoading} audioBlob={audioBlob} audioUrl={audioUrl} recordingSeconds={recordingSeconds} inputVolume={inputVolume} analyserRef={analyserRef} canvasRef={canvasRef} audioRef={audioRef} onStart={startRecording} onStop={stopRecording} onSearch={submitHumming} onReplay={startRecording} onUpload={handleAudioUpload} matches={matches} candidates={response?.candidates || []} analysis={response?.analysis} /></section>
      {error && <p className="error-message">{error}</p>}
      <MelodyAnalysis analysis={response?.analysis} />
      <MelodyPipeline />
      <MatchResults matches={matches} details={response?.details} candidates={response?.candidates || []} status={response?.status} reason={response?.reason} hasSearched={Boolean(response)} aiInsights={aiInsights} onSelect={setSelectedSong} />
      {reasoningFeatures.length > 0 && <MatchReasoningBoard features={reasoningFeatures} />}
      <MelodyDNA analysis={response?.analysis} selectedSong={selectedSong} details={response?.details} />
      <MelodyLab audioUrl={audioUrl} isRecording={isRecording} analyserRef={analyserRef} contour={response?.analysis?.pitch_contour} />
    </main>
    <footer><span>MelodyMatch</span><span>YIN pitch tracking · subsequence DTW</span></footer>
  </div>;
}
