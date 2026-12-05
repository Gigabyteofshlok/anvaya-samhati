import { useState, useRef, useEffect } from 'react'
import {
  Mic, MicOff, Pause, Play, Upload, Sparkles,
  ShieldCheck, ChevronDown, ChevronUp, AlertTriangle, Activity, CheckCircle2,
} from 'lucide-react'
import clsx from 'clsx'
import api from '../lib/api'
import { pcmWave } from '../lib/voiceAudio'

interface VoiceCopilotProps {
  patientId?: string
  patientName?: string
  encounterId?: string
  role?: 'doctor' | 'nurse'
  embedded?: boolean
  onSaveNote?: (title: string, content: string, noteType: string) => Promise<void>
  onCommand?: (command: string) => void
}

type VoiceStage =
  | 'Waiting for microphone'
  | 'Recording'
  | 'Paused'
  | 'Transcribing'
  | 'Understanding conversation'
  | 'Running relevant models'
  | 'Review required'
  | 'Approved & saved'
  | 'Processing failed'

export default function VoiceCopilot({
  patientId,
  patientName,
  encounterId,
  role = 'doctor',
  embedded = false,
}: VoiceCopilotProps) {
  const [isExpanded, setIsExpanded] = useState(false)
  const [consentConfirmed, setConsentConfirmed] = useState(false)
  const [stage, setStage] = useState<VoiceStage>('Waiting for microphone')
  const [language, setLanguage] = useState<'auto' | 'en' | 'hi' | 'mr'>('auto')
  const [durationSec, setDurationSec] = useState(0)
  const [wsStatus, setWsStatus] = useState<'disconnected' | 'connecting' | 'connected' | 'error'>('disconnected')
  const [chunksSent, setChunksSent] = useState(0)
  const [chunksReceived, setChunksReceived] = useState(0)
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [deviceId, setDeviceId] = useState('')
  const [inputDetails, setInputDetails] = useState('')
  const [quality, setQuality] = useState('')
  const captureContext = useRef<AudioContext | null>(null)
  const [transcript, setTranscript] = useState('')
  const [transcriptId, setTranscriptId] = useState<string | null>(null)
  const [extracted, setExtracted] = useState<any>(null)
  const [mlResults, setMlResults] = useState<any>(null)
  const [soapNote, setSoapNote] = useState({ subjective: '', objective: '', assessment: '', plan: '' })
  const [errorMsg, setErrorMsg] = useState('')
  const [statusMessage, setStatusMessage] = useState('')
  const [isApproving, setIsApproving] = useState(false)
  const [audioRetained, setAudioRetained] = useState(false)
  const [segments, setSegments] = useState<any[]>([])
  const [liveDraft, setLiveDraft] = useState<{model: string; generated_at: string; duration_ms: number; sections: Record<string, string[]>} | null>(null)
  const [liveEdits, setLiveEdits] = useState<Record<string, string>>({})
  const [noteStatus, setNoteStatus] = useState('Waiting for finalized speech')
  const [noteBusy, setNoteBusy] = useState(false)
  const [liveId, setLiveId] = useState<string | null>(null)
  const processed = useRef(0)

  const generateLiveDraft = async (section?: string) => {
    if (!liveId || noteBusy) return
    setNoteBusy(true)
    setNoteStatus('Generating locally…')
    const count = segments.length
    try {
      const { data } = await api.post(`/voice/${liveId}/live-note`, { section }, { timeout: 105_000 })
      setLiveDraft((previous) => ({ ...data, sections: { ...previous?.sections, ...data.sections } }))
      setNoteStatus('Draft updated')
    } catch (error: any) {
      setNoteStatus(error.response?.data?.detail || 'Draft request timed out or disconnected. Retry from saved speech.')
    } finally {
      if (!section) processed.current = count
      setNoteBusy(false)
    }
  }

  useEffect(() => {
    if (!liveId || noteBusy || segments.length <= processed.current) return
    const timer = window.setTimeout(() => void generateLiveDraft(), 900)
    return () => window.clearTimeout(timer)
  }, [liveId, segments.length, noteBusy])

  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const finalizeAfterStopRef = useRef(false)
  const wsRef = useRef<WebSocket | null>(null)
  const timerRef = useRef<number | null>(null)
  const audioChunksRef = useRef<Blob[]>([])

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current)
      mediaRecorderRef.current?.stream.getTracks().forEach((track) => track.stop())
      void captureContext.current?.close()
      wsRef.current?.close()
    }
  }, [])

  const applyPipelineResult = (data: any) => {
    setTranscriptId(data.transcript_id || null)
    if (data.transcript_id && audioChunksRef.current.length > 0) void attachLiveAudio(data.transcript_id)
    if (data.transcript) setTranscript(data.transcript)
    if (data.segments) setSegments(data.segments)
    if (data.extracted) {
      setExtracted(data.extracted)
      const soap = data.extracted?.ai_interpretation?.soap_draft || {}
      setSoapNote({
        subjective: soap.subjective || '',
        objective: soap.objective || '',
        assessment: soap.assessment || '',
        plan: soap.plan || '',
      })
    }
    if (data.ml_results) setMlResults(data.ml_results)
    setStage('Review required')
    setAudioRetained(Boolean(data.raw_audio_retained))
    setStatusMessage('AI draft & eligible ML predictions ready. Clinician review required.')
  }

  const startRecording = async () => {
    setErrorMsg('')
    if (!patientId) {
      setErrorMsg('Select a patient before starting a voice consultation.')
      return
    }
    if (!consentConfirmed) {
      setErrorMsg('Informed patient consent must be confirmed before recording.')
      return
    }
    let stream: MediaStream | undefined
    setWsStatus('connecting')
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: {
        channelCount: 1, echoCancellation: true, noiseSuppression: true,
        ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
      } })
      if (!stream.getAudioTracks().some(track => track.enabled && track.readyState === 'live')) {
        throw new Error('No active microphone track.')
      }
      const input = stream
      const track = input.getAudioTracks()[0]
      if (/loopback|stereo mix|what u hear|monitor of/i.test(track.label)) {
        throw new Error('Select a physical microphone instead of the loopback input.')
      }
      setInputDetails(`${track.label || 'Selected input'} · ${track.getSettings().sampleRate ?? 'unknown'} Hz`)
      setDevices((await navigator.mediaDevices.enumerateDevices()).filter(device => device.kind === 'audioinput'))
      const tokenRes = await api.post('/voice/ws-token', {
        patient_id: patientId,
        encounter_id: encounterId,
        consent_confirmed: true,
      })
      const wsToken = tokenRes.data.ws_token
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const ws = new WebSocket(`${proto}//${window.location.host}/api/v1/voice/ws?token=${encodeURIComponent(wsToken)}&language=${language}`)

      wsRef.current = ws
      await new Promise<void>((resolve, reject) => {
        let settled = false
        const timeout = window.setTimeout(() => {
          if (settled) return
          settled = true
          ws.close(4008, 'Handshake timeout')
          reject(new Error('Voice handshake timed out after 8 seconds. Check the API WebSocket proxy.'))
        }, 8000)
        const fail = (event?: Event) => {
          if (settled) return
          settled = true
          window.clearTimeout(timeout)
          const close = event as CloseEvent | undefined
          const code = close?.code ? ` (code ${close.code}${close.reason ? `: ${close.reason}` : ''})` : ''
          reject(new Error(`Voice WebSocket handshake failed${code}. Check the API and WebSocket proxy.`))
        }
        ws.onerror = fail
        ws.onclose = fail
        ws.onmessage = (event) => {
          let message: any
          try { message = JSON.parse(event.data) } catch { return }
          if (message.state === 'error') {
            fail()
            return
          }
          if (message.state !== 'waiting_for_audio' || settled) return
          settled = true
          window.clearTimeout(timeout)
          resolve()
        }
      })
      setWsStatus('connected')
      ws.onerror = () => {
        setWsStatus('error')
        setStage('Processing failed')
        setErrorMsg('Voice WebSocket connection failed.')
      }
      ws.onclose = (event) => {
        setWsStatus('disconnected')
        if (timerRef.current) window.clearInterval(timerRef.current)
        input.getTracks().forEach(track => track.stop())
        if (event.code !== 1000) {
          setStage('Processing failed')
          setErrorMsg(`Voice connection closed (code ${event.code}${event.reason ? `: ${event.reason}` : ''}). Start a new recording to reconnect.`)
        }
      }
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data)
        if (msg.state === 'transcribing') {
          setChunksReceived(count => count + 1)
          setStage('Transcribing')
        }
        else if (msg.state === 'understanding_conversation') setStage('Understanding conversation')
        else if (msg.state === 'running_relevant_models') setStage('Running relevant models')
        else if (msg.state === 'partial_transcript') {
          setQuality(msg.quality || 'UNVERIFIED')
          if (msg.transcript_id) setLiveId(msg.transcript_id)
          setTranscript(msg.transcript || '')
          if (msg.new_segments?.length) setSegments((prev) => [...prev, ...msg.new_segments])
        } else if (msg.state === 'review_required') {
          applyPipelineResult(msg)
        } else if (msg.state === 'error') {
          setErrorMsg(msg.detail || 'Voice processing error.')
          setStage('Processing failed')
        }
      }
      wsRef.current = ws

      const context = new AudioContext()
      captureContext.current = context
      await context.audioWorklet.addModule('/voice-capture.js')
      await context.resume()
      const processor = new AudioWorkletNode(context, 'voice-capture')
      const source = context.createMediaStreamSource(input)
      const mute = context.createGain()
      mute.gain.value = 0
      source.connect(processor).connect(mute).connect(context.destination)
      const recorder = new MediaRecorder(input)
      let frames: Float32Array[] = []
      let sampleCount = 0
      const flush = () => {
        if (!sampleCount || ws.readyState !== WebSocket.OPEN) return
        ws.send(pcmWave(frames, context.sampleRate))
        setChunksSent(count => count + 1)
        frames = []
        sampleCount = 0
      }
      processor.port.onmessage = (event: MessageEvent<Float32Array>) => {
        if (recorder.state !== 'recording') return
        frames.push(event.data)
        sampleCount += event.data.length
        if (sampleCount >= context.sampleRate * 3) flush()
      }
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data)
      }
      recorder.onstop = () => {
        flush()
        input.getTracks().forEach((t) => t.stop())
        if (context.state !== 'closed') void context.close()
        if (finalizeAfterStopRef.current && ws.readyState === WebSocket.OPEN) {
          finalizeAfterStopRef.current = false
          setStage('Understanding conversation')
          ws.send(JSON.stringify({ action: 'finalize' }))
        }
      }
      recorder.start(4000)
      audioChunksRef.current = []
      mediaRecorderRef.current = recorder
      setDurationSec(0)
      setChunksSent(0)
      setChunksReceived(0)
      setSegments([])
      setLiveId(null)
      setLiveDraft(null)
      setLiveEdits({})
      processed.current = 0
      timerRef.current = window.setInterval(() => setDurationSec((s) => s + 1), 1000)
      setStage('Recording')
      setStatusMessage('Recording consented consultation...')
    } catch (err: any) {
      stream?.getTracks().forEach(track => track.stop())
      wsRef.current?.close()
      if (captureContext.current?.state !== 'closed') void captureContext.current?.close()
      setWsStatus('error')
      setStage('Processing failed')
      setErrorMsg(err?.response?.data?.detail || err?.message || 'Microphone permission denied or unavailable.')
    }
  }

  const togglePause = () => {
    const rec = mediaRecorderRef.current
    if (!rec) return
    if (rec.state === 'recording') {
      rec.pause()
      setStage('Paused')
    } else if (rec.state === 'paused') {
      rec.resume()
      setStage('Recording')
    }
  }

  const stopRecording = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    const rec = mediaRecorderRef.current
    if (rec && rec.state !== 'inactive') {
      finalizeAfterStopRef.current = true
      rec.stop()
    } else if (wsRef.current?.readyState === WebSocket.OPEN) {
      setStage('Understanding conversation')
      wsRef.current.send(JSON.stringify({ action: 'finalize' }))
    }
  }

  const attachLiveAudio = async (id: string) => {
    if (!audioChunksRef.current.length) return
    const blob = new Blob(audioChunksRef.current, { type: mediaRecorderRef.current?.mimeType || 'audio/webm' })
    const fd = new FormData()
    fd.append('file', blob, 'consultation.webm')
    try {
      await api.post(`/voice/${id}/audio`, fd)
      setAudioRetained(true)
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Transcript saved, but the original recording could not be retained.')
    }
  }

  const handleAudioUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file || !patientId) return
    if (!consentConfirmed) {
      setErrorMsg('Confirm patient consent before uploading consultation audio.')
      return
    }
    setErrorMsg('')
    setStage('Transcribing')
    try {
      const fd = new FormData()
      fd.append('patient_id', patientId)
      fd.append('consent_confirmed', 'true')
      fd.append('language', language)
      if (encounterId) fd.append('encounter_id', encounterId)
      fd.append('file', file)
      const res = await api.post('/voice/upload', fd, { timeout: 180_000 })
      applyPipelineResult(res.data)
    } catch (err: any) {
      setStage('Processing failed')
      const detail = err?.response?.data?.detail || 'Audio upload transcription failed.'
      setWsStatus('disconnected')
      setErrorMsg(`Audio upload: ${detail}`)
    }
  }

  const handleProcessEditedTranscript = async () => {
    if (!patientId || !transcript.trim()) return
    if (!consentConfirmed) {
      setErrorMsg('Confirm patient consent first.')
      return
    }
    setErrorMsg('')
    setStage('Understanding conversation')
    try {
      const res = await api.post('/voice/transcript', {
        patient_id: patientId,
        transcript_text: transcript,
        language,
        consent_confirmed: true,
      })
      applyPipelineResult(res.data)
    } catch (err: any) {
      setStage('Processing failed')
      setErrorMsg(err?.response?.data?.detail || 'Failed to process transcript.')
    }
  }

  const handleApproveAndSave = async () => {
    if (!transcriptId) return
    setIsApproving(true)
    setErrorMsg('')
    try {
      const noteType = role === 'nurse' ? 'NURSING_NOTE' : 'PROGRESS_NOTE'
      const title = role === 'nurse'
        ? `Nursing Voice Note - ${new Date().toLocaleTimeString('en-IN')}`
        : `Approved Voice SOAP Note - ${new Date().toLocaleTimeString('en-IN')}`
      const soapContent =
        `## SUBJECTIVE\n${soapNote.subjective}\n\n` +
        `## OBJECTIVE\n${soapNote.objective}\n\n` +
        `## ASSESSMENT\n${soapNote.assessment}\n\n` +
        `## PLAN\n${soapNote.plan}`
      const content = liveDraft ? Object.entries(liveDraft.sections).map(([section, bullets]) =>
        `## ${section}\n${liveEdits[section] ?? (bullets.join('\n') || 'Not documented')}`
      ).join('\n\n') : soapContent

      await api.post(`/voice/${transcriptId}/approve`, {
        edited_transcript: transcript,
        note_title: title,
        note_content: content,
        note_type: noteType,
        create_follow_up_tasks: true,
      })
      setStage('Approved & saved')
      setStatusMessage('Approved note persisted to patient record & anchored to blockchain.')
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Approval failed.')
    } finally {
      setIsApproving(false)
    }
  }

  const isRec = mediaRecorderRef.current?.state === 'recording' || mediaRecorderRef.current?.state === 'paused'

  return (
    <div className={clsx(embedded ? 'w-full rounded-2xl overflow-hidden border border-slate-700 bg-slate-900 text-white' : 'fixed bottom-5 right-5 z-50 w-[420px] max-w-[calc(100vw-2rem)] shadow-2xl rounded-2xl overflow-hidden border border-slate-700 bg-slate-900 text-white')}>
      <div
        onClick={() => setIsExpanded(!isExpanded)}
        className="p-3 bg-slate-950 flex items-center justify-between cursor-pointer border-b border-slate-800"
      >
        <div className="flex items-center gap-2.5">
          <div className={clsx('w-8 h-8 rounded-lg flex items-center justify-center', isRec ? 'bg-red-600 animate-pulse' : 'bg-blue-600')}>
            <Mic size={16} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold">ANVAYA Voice Intelligence</span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-teal-300">{stage}</span>
            </div>
            <p className="text-[10px] text-slate-400">
              {patientName ? `Patient: ${patientName}` : 'Select a patient'} • WS: {wsStatus}
              {isRec ? ` • ${durationSec}s` : ''}
            </p>
          </div>
        </div>
        {isExpanded ? <ChevronDown size={18} /> : <ChevronUp size={18} />}
      </div>

      {(isExpanded || embedded) && (
        <div className={clsx('grid', embedded && 'lg:grid-cols-2')}>
        <div className="p-4 space-y-3 max-h-[540px] overflow-y-auto text-xs">
          <h3 className="font-semibold">Live transcription</h3>
          <label>Microphone <select className="bg-slate-800" value={deviceId} disabled={isRec || wsStatus === 'connecting'} onChange={event => setDeviceId(event.target.value)}>
            <option value="">System default microphone</option>
            {devices.filter(device => device.deviceId && device.deviceId !== 'default').map((device, index) =>
              <option key={device.deviceId} value={device.deviceId}>{device.label || `Input ${index + 1}`}</option>)}
          </select></label>
          <button type="button" className="ml-2 underline" onClick={async () => {
            try { setDevices((await navigator.mediaDevices.enumerateDevices()).filter(device => device.kind === 'audioinput')) }
            catch { setErrorMsg('Microphone devices could not be listed.') }
          }}>Refresh inputs</button>
          <p>{inputDetails} {quality && `· ${quality.toLowerCase().replaceAll('_', ' ')}`}</p>
          <p role="status">Socket {wsStatus} · Recorder {mediaRecorderRef.current?.state ?? 'inactive'} · Audio chunks sent {chunksSent}, received {chunksReceived} · {segments.length} segments</p>
          <label className="flex items-start gap-2 p-2.5 bg-slate-800/80 rounded-xl border border-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={consentConfirmed}
              onChange={(e) => setConsentConfirmed(e.target.checked)}
              className="mt-0.5"
            />
            <span className="text-[11px] text-slate-200">
              <ShieldCheck size={13} className="inline text-emerald-400 mr-1" />
              <strong>Patient Consent Confirmed:</strong> Informed consent obtained for local Whisper + Gemma processing. Original audio is retained only in secure patient-scoped storage and can be deleted by the recording clinician.
            </span>
          </label>

          {errorMsg && (
            <div className="p-2 bg-red-950/70 border border-red-800 rounded-lg text-red-200 text-[11px] flex items-center gap-1.5">
              <AlertTriangle size={13} /> {errorMsg}
            </div>
          )}
          {statusMessage && <p className="text-[11px] text-teal-300 italic">{statusMessage}</p>}

          <div className="flex items-center justify-between gap-2">
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as any)}
              className="bg-slate-800 border border-slate-700 rounded-lg px-2 py-1.5 text-[11px]"
            >
              <option value="auto">Auto Detect (EN/HI/MR)</option>
              <option value="en">English</option>
              <option value="hi">Hindi</option>
              <option value="mr">Marathi</option>
            </select>

            <div className="flex items-center gap-1.5">
              {!isRec ? (
                <button type="button" disabled={wsStatus === 'connecting'} onClick={startRecording} className="bg-blue-600 hover:bg-blue-700 px-3 py-1.5 rounded-lg flex items-center gap-1 font-medium">
                  <Mic size={13} /> Start
                </button>
              ) : (
                <>
                  <button type="button" onClick={togglePause} className="bg-amber-600 hover:bg-amber-700 px-2.5 py-1.5 rounded-lg flex items-center gap-1">
                    {stage === 'Paused' ? <Play size={13} /> : <Pause size={13} />}
                  </button>
                  <button type="button" onClick={stopRecording} className="bg-red-600 hover:bg-red-700 px-3 py-1.5 rounded-lg flex items-center gap-1 font-medium">
                    <MicOff size={13} /> Stop
                  </button>
                </>
              )}
              <label className="bg-slate-800 hover:bg-slate-700 border border-slate-700 px-2.5 py-1.5 rounded-lg cursor-pointer flex items-center gap-1">
                <Upload size={13} /> Audio
                <input type="file" accept=".wav,.mp3,.webm,.ogg,.m4a" onChange={handleAudioUpload} className="hidden" />
              </label>
            </div>
          </div>
          <p className="text-[10px] text-slate-400">Translation: original transcript is preserved. No local Hindi/Marathi translation model is installed, so the system will not relabel or fabricate translated text.</p>

          <textarea
            rows={3}
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            placeholder="Transcript (editable before AI extraction)..."
            className="w-full bg-slate-950 border border-slate-800 rounded-xl p-2.5 text-xs text-slate-200"
          />

          <button
            type="button"
            onClick={handleProcessEditedTranscript}
            disabled={!transcript.trim()}
            className="w-full bg-slate-800 hover:bg-slate-700 disabled:opacity-50 py-1.5 rounded-lg border border-slate-700 flex items-center justify-center gap-1.5"
          >
            <Sparkles size={13} className="text-amber-400" /> Extract Clinical Facts & Trigger Eligible ML
          </button>

          {extracted && (
            <div className="p-2.5 bg-slate-950 rounded-xl border border-slate-800 space-y-1.5 text-[11px]">
              <div className="font-bold text-teal-300">Extracted Clinical Facts ({extracted.extraction_engine})</div>
              <div><strong>Symptoms:</strong> {(extracted.patient_reported?.symptoms || []).join(', ') || 'None'}</div>
              <div><strong>Negated:</strong> {(extracted.patient_reported?.negated_symptoms || []).join(', ') || 'None'}</div>
              <div>
                <strong>Vitals:</strong>{' '}
                {Object.entries(extracted.clinician_observed?.vital_signs || {})
                  .filter(([, v]) => v !== null)
                  .map(([k, v]) => `${k}=${v}`)
                  .join(', ') || 'None'}
              </div>
            </div>
          )}

          {mlResults?.models && (
            <div className="p-2.5 bg-slate-950 rounded-xl border border-slate-800 space-y-1 text-[11px]">
              <div className="font-bold text-blue-300 flex items-center gap-1">
                <Activity size={13} /> Voice-to-ML Routing Results
              </div>
              {Object.entries(mlResults.models).map(([mId, res]: [string, any]) => (
                <div key={mId} className="flex justify-between border-b border-slate-900 py-0.5">
                  <span className="font-mono">{mId}</span>
                  <span className={res.status === 'COMPLETED' ? 'text-emerald-400' : 'text-amber-400'}>
                    {res.status === 'COMPLETED'
                      ? res.risk_category || res.prediction?.predicted_value || 'OK'
                      : res.status}
                  </span>
                </div>
              ))}
            </div>
          )}

          {segments.length > 0 && <div className="max-h-40 overflow-y-auto space-y-1" aria-label="Finalized transcript">{segments.map((segment, index) => (
            <p key={index}>{Number(segment.start ?? 0).toFixed(1)}s · {segment.speaker || 'Unknown'} · {segment.text}</p>
          ))}</div>}
          {transcriptId && stage === 'Review required' && (
            <div className="space-y-1.5 p-2.5 bg-slate-950 rounded-xl border border-slate-800">
              <div className="font-bold text-teal-300">Editable SOAP Draft (Clinician Approval Required)</div>
              {segments.length > 0 && <div className="max-h-40 overflow-y-auto border border-slate-800 rounded p-2 space-y-1"><div className="text-[10px] text-slate-500 uppercase">Finalized live segments</div>{segments.map((segment:any, index:number) => <div key={`${segment.id || index}-${segment.start}`} className="flex gap-2"><span className="text-slate-500 font-mono">{Number(segment.start || 0).toFixed(1)}s</span><span className="text-teal-200">{segment.speaker || 'Unknown'}:</span><span>{segment.text}</span></div>)}</div>}
              {(['subjective', 'objective', 'assessment', 'plan'] as const).map((k) => (
                <textarea
                  key={k}
                  rows={2}
                  value={soapNote[k]}
                  onChange={(e) => setSoapNote({ ...soapNote, [k]: e.target.value })}
                  placeholder={k.toUpperCase()}
                  className="w-full bg-slate-900 border border-slate-800 rounded p-1.5 text-[11px]"
                />
              ))}
              <button
                type="button"
                onClick={handleApproveAndSave}
                disabled={isApproving || noteBusy}
                className="w-full bg-emerald-600 hover:bg-emerald-700 py-2 rounded-lg font-medium flex items-center justify-center gap-1.5"
              >
                <CheckCircle2 size={14} /> {isApproving ? 'Approving...' : 'Approve & Commit to Patient Record'}
              </button>
              {audioRetained && <audio className="w-full pt-2" controls src={`/api/v1/voice/${transcriptId}/audio`} />}
            </div>
          )}
        </div>
        <section className="max-h-[540px] overflow-y-auto border border-slate-700 p-4 space-y-3 text-xs">
          <h3 className="font-semibold">Ollama clinical draft</h3>
          <p role="status">{noteStatus}</p>
          {liveDraft && <p>{liveDraft.model} · {new Date(liveDraft.generated_at).toLocaleTimeString()} · {liveDraft.duration_ms} ms</p>}
          {liveId && <button type="button" disabled={noteBusy} onClick={() => void generateLiveDraft()} className="underline">Retry or refresh draft</button>}
          {liveId && liveDraft && <button type="button" className="ml-3 underline" onClick={async () => {
            try {
              await api.patch(`/voice/${liveId}/live-note`, liveEdits)
              setNoteStatus('Edits saved')
            } catch {
              setNoteStatus('Could not save edits. Retry before leaving.')
            }
          }}>Save draft edits</button>}
          {!isRec && patientId && <button type="button" className="ml-3 underline" onClick={async () => {
            try {
              const { data: history } = await api.get(`/voice/patient/${patientId}`)
              const recent = history.find((row: any) => row.extracted_entities?.live_note_revisions?.length &&
                (!encounterId || row.encounter_id === encounterId))
              if (!recent) { setNoteStatus('No saved draft found for this consultation'); return }
              const { data } = await api.get(`/voice/${recent.id}`)
              const revisions = data.extracted_entities.live_note_revisions
              setLiveDraft({ ...revisions.at(-1), sections: Object.assign({}, ...revisions.map((item: any) => item.sections)) })
              setLiveEdits(data.extracted_entities.live_note_edits || {})
              processed.current = data.segments.length
              setSegments(data.segments)
              setLiveId(data.id)
              setTranscriptId(data.id)
              setTranscript(data.edited_transcript ?? data.raw_transcript)
              setSoapNote(data.soap_draft || {})
              setStage(data.approval_status === 'PENDING_REVIEW' ? 'Review required' : 'Waiting for microphone')
              setNoteStatus(`Saved consultation · ${data.approval_status}`)
            } catch {
              setNoteStatus('Could not reopen the saved consultation')
            }
          }}>Reopen saved draft</button>}
          {Object.entries(liveDraft?.sections ?? {}).map(([section, bullets]) => (
            <div key={section} className="space-y-1">
              <label className="block">{section}
                <textarea className="block w-full bg-slate-950 p-2" rows={2} value={liveEdits[section] ?? (bullets.join('\n') || 'Not documented')}
                  onChange={(event) => setLiveEdits((previous) => ({ ...previous, [section]: event.target.value }))} />
              </label>
              <button type="button" disabled={noteBusy} className="underline" onClick={() => void generateLiveDraft(section)}>Regenerate section</button>
            </div>
          ))}
        </section>
        </div>
      )}
    </div>
  )
}
