import { useEffect, useRef, useState } from 'react';
import {
  FileText, UploadCloud, Search, Sparkles, Trash2, Files, MessageSquareText, Video, Play, Captions, Send,
  ShieldCheck, Zap, BookOpen, Clock3, CheckCircle2, AlertCircle, LoaderCircle,
  ChevronRight, X, Menu, Database, PanelTop, Brain, GraduationCap, Layers, FileQuestion, Copy, Mic, Volume2, CalendarDays, Plus, Check
} from 'lucide-react';
import Scene from './Scene.jsx';

const API = 'http://127.0.0.1:8000/api';
const authHeaders = () => ({});

export default function App() {
  const [docs,setDocs] = useState([]);
  const [voiceListening,setVoiceListening] = useState(false);
  const [plannerTask,setPlannerTask] = useState('');
  const [plannerTasks,setPlannerTasks] = useState(()=>{try{return JSON.parse(localStorage.getItem('documind_tasks')||'[]')}catch{return []}});

  const [question,setQuestion] = useState('');
  const [language,setLanguage] = useState('English');
  const [answerFormat,setAnswerFormat] = useState('Explain simply');
  const [answer,setAnswer] = useState(null);
  const [loading,setLoading] = useState(false);
  const [uploading,setUploading] = useState(false);
  const [notice,setNotice] = useState('');
  const [history,setHistory] = useState([]);
  const [drag,setDrag] = useState(false);
  const [studyMode,setStudyMode] = useState('summarize');
  const [studyResult,setStudyResult] = useState(null);
  const [studyLoading,setStudyLoading] = useState(false);
  const [selectedDoc,setSelectedDoc] = useState('');
  const [revealedCards,setRevealedCards] = useState({});
  const [quizAnswers,setQuizAnswers] = useState({});
  const [paperResult,setPaperResult] = useState('');
  const [paperLoading,setPaperLoading] = useState(false);
  const [mockExam,setMockExam] = useState(null);
  const [mockAnswers,setMockAnswers] = useState({});
  const [mockResult,setMockResult] = useState(null);
  const [analytics,setAnalytics] = useState(null);
  const [knowledgeGraph,setKnowledgeGraph] = useState(null);
  const [health,setHealth] = useState(null);
  const [readerDoc,setReaderDoc] = useState(null);
  const [videos,setVideos] = useState([]);
  const [selectedVideo,setSelectedVideo] = useState('');
  const [videoQuestion,setVideoQuestion] = useState('');
  const [videoAnswer,setVideoAnswer] = useState(null);
  const [videoSummary,setVideoSummary] = useState('');
  const [videoQuiz,setVideoQuiz] = useState('');
  const [videoTranscript,setVideoTranscript] = useState([]);
  const [videoBusy,setVideoBusy] = useState(false);
  const [videoFile,setVideoFile] = useState(null);
  const videoPlayer = useRef(null);
  const fileInput = useRef(null);

  function startVoice() {
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    if(!Speech) { setNotice('Voice input is not supported here. Try Chrome or Edge over localhost/HTTPS.'); return; }
    const recognition = new Speech(); recognition.lang = language === 'Kannada' ? 'kn-IN' : language === 'Hindi' ? 'hi-IN' : 'en-IN';
    recognition.interimResults = false; recognition.maxAlternatives = 1;
    recognition.onresult = event => { setQuestion(event.results[0][0].transcript); setVoiceListening(false); };
    recognition.onerror = () => { setVoiceListening(false); setNotice('Microphone unavailable or permission denied.'); };
    recognition.onend = () => setVoiceListening(false); window.__documindRecognition = recognition; setVoiceListening(true); recognition.start();
  }
  function stopVoice() { try { window.__documindRecognition?.stop(); } catch {} setVoiceListening(false); }
  function speakAnswer() {
    if(!answer?.answer || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel(); const utterance = new SpeechSynthesisUtterance(answer.answer);
    utterance.lang = language === 'Kannada' ? 'kn-IN' : language === 'Hindi' ? 'hi-IN' : 'en-IN'; window.speechSynthesis.speak(utterance);
  }
  async function loadTasks() {
    try { const r=await fetch(`${API}/tasks`); const d=await r.json(); if(r.ok) setPlannerTasks(d.tasks||[]); } catch {}
  }
  async function addPlannerTask(e) {
    e.preventDefault(); if(!plannerTask.trim()) return;
    try {
      const r=await fetch(`${API}/tasks`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:plannerTask.trim()})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Could not save task');
      setPlannerTasks(old=>[d,...old]); setPlannerTask('');
    } catch(err) { setNotice(err.message); }
  }
  async function togglePlannerTask(id) {
    try { const r=await fetch(`${API}/tasks/${id}`,{method:'PATCH'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Could not update task'); setPlannerTasks(old=>old.map(t=>t.id===id?{...t,done:d.done}:t)); }
    catch(err) { setNotice(err.message); }
  }
  async function removePlannerTask(id) {
    try { const r=await fetch(`${API}/tasks/${id}`,{method:'DELETE'}); if(!r.ok) throw new Error('Could not delete task'); setPlannerTasks(old=>old.filter(t=>t.id!==id)); }
    catch(err) { setNotice(err.message); }
  }
  async function loadHistory() {
    try {
      const r=await fetch(`${API}/history`); const d=await r.json();
      if(r.ok) setHistory((d.history||[]).map(h=>({question:h.question,found:!!h.found,time:new Date(h.created_at).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})})));
    } catch {}
  }
  async function loadDashboardData() {
    try {
      const [h,a,g]=await Promise.all([fetch(`${API}/health`),fetch(`${API}/analytics`),fetch(`${API}/knowledge-graph`)]);
      if(h.ok) setHealth(await h.json()); if(a.ok) setAnalytics(await a.json()); if(g.ok) setKnowledgeGraph(await g.json());
    } catch {}
  }
  async function openDocumentReader(doc) {
    try {
      const r=await fetch(`${API}/documents/${doc.id}/pages`); const d=await r.json();
      if(!r.ok) throw new Error(d.detail||'Could not open document');
      setReaderDoc(d);
    } catch(e) { setNotice(e.message); }
  }
  async function generatePaper() {
    setPaperLoading(true); setPaperResult('');
    try {
      const r=await fetch(`${API}/study/question-paper`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({document_id:selectedDoc||null,language,count:10,marks:5})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Question paper generation failed');
      setPaperResult(d.paper||'No paper returned.'); setNotice(d.method||'Question paper ready.');
    } catch(e) { setNotice(e.message); } finally { setPaperLoading(false); }
  }
  async function startMockExam() {
    setMockResult(null); setMockAnswers({});
    try {
      const r=await fetch(`${API}/mock-exam/create`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({document_id:selectedDoc||null,count:10,language})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Could not create mock exam'); setMockExam(d);
    } catch(e) { setNotice(e.message); }
  }
  async function submitMockExam() {
    if(!mockExam) return;
    try {
      const r=await fetch(`${API}/mock-exam/submit`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({exam_id:mockExam.exam_id,answers:mockAnswers})});
      const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Could not submit exam');
      setMockResult(d); loadDashboardData();
    } catch(e) { setNotice(e.message); }
  }

  async function loadVideos() {
    try { const r=await fetch(`${API}/videos`); const d=await r.json(); if(r.ok) { setVideos(d.videos||[]); if(!selectedVideo && d.videos?.length) setSelectedVideo(d.videos[0].id); } } catch {}
  }
  async function uploadVideo() {
    if(!videoFile) return;
    setVideoBusy(true); setNotice('Uploading video…');
    try { const form=new FormData(); form.append('file',videoFile); const r=await fetch(`${API}/videos/upload`,{method:'POST',body:form}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Video upload failed'); setVideoFile(null); setVideoTranscript([]); setVideoAnswer(null); setVideoSummary(''); setVideoQuiz(''); setNotice(d.message); await loadVideos(); setSelectedVideo(d.id); }
    catch(e) { setNotice(e.message); } finally { setVideoBusy(false); }
  }
  async function transcribeVideo() {
    if(!selectedVideo) return; setVideoBusy(true); setNotice('Extracting audio and transcribing. This may take time for long videos…');
    try { const r=await fetch(`${API}/videos/${selectedVideo}/transcribe`,{method:'POST'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Transcription failed'); setVideoTranscript(d.segments||[]); setNotice(d.message); await loadVideos(); }
    catch(e) { setNotice(e.message); } finally { setVideoBusy(false); }
  }
  async function askVideo(e) {
    e?.preventDefault(); if(!selectedVideo||!videoQuestion.trim()) return; setVideoBusy(true); setVideoAnswer(null);
    try { const r=await fetch(`${API}/videos/${selectedVideo}/ask`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:videoQuestion,language})}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Video question failed'); setVideoAnswer(d); }
    catch(e) { setNotice(e.message); } finally { setVideoBusy(false); }
  }
  async function generateVideoResource(kind) {
    if(!selectedVideo) return; setVideoBusy(true); setNotice(`Generating video ${kind}…`);
    try { const r=await fetch(`${API}/videos/${selectedVideo}/${kind}`,{method:'POST'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||`Video ${kind} failed`); if(kind==='summarize') setVideoSummary(d.summary||''); else setVideoQuiz(d.quiz||''); setNotice(d.method||'Ready.'); }
    catch(e) { setNotice(e.message); } finally { setVideoBusy(false); }
  }
  async function loadSelectedTranscript(id) {
    if(!id) return; try { const r=await fetch(`${API}/videos/${id}/transcript`); const d=await r.json(); setVideoTranscript(r.ok?(d.segments||[]):[]); } catch { setVideoTranscript([]); }
    setVideoAnswer(null); setVideoSummary(''); setVideoQuiz('');
  }
  async function deleteVideo(id) {
    try { const r=await fetch(`${API}/videos/${id}`,{method:'DELETE'}); const d=await r.json(); if(!r.ok) throw new Error(d.detail||'Could not delete video'); setNotice(d.message); setSelectedVideo(''); setVideoTranscript([]); await loadVideos(); }
    catch(e) { setNotice(e.message); }
  }

  async function loadDocs() {
    try {
      const r = await fetch(`${API}/documents`,{headers:authHeaders()});
      const data = await r.json();
      if (r.ok) setDocs(data.documents || []);
    } catch { setNotice('Backend is not connected. Start the FastAPI server on port 8000.'); }
  }
  useEffect(()=>{ loadDocs(); loadTasks(); loadDashboardData(); loadHistory(); loadVideos(); },[]);
  useEffect(()=>{ if(selectedVideo) loadSelectedTranscript(selectedVideo); },[selectedVideo]);

  async function uploadFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    const form = new FormData();
    files.forEach(file=>form.append('files',file));
    setUploading(true); setNotice('');
    try {
      const r = await fetch(`${API}/documents/upload`,{method:'POST',headers:authHeaders(),body:form});
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || 'Upload failed');
      setNotice(`${data.uploaded.length} document(s) indexed successfully.`);
      await loadDocs(); loadDashboardData();
    } catch(e) { setNotice(e.message || 'Could not upload documents.'); }
    finally { setUploading(false); if(fileInput.current) fileInput.current.value=''; }
  }

  async function askQuestion(e) {
    e?.preventDefault();
    if (!question.trim()) return;
    setLoading(true); setAnswer(null);
    try {
      const r = await fetch(`${API}/ask`,{
        method:'POST',headers:{'Content-Type':'application/json',...authHeaders()},
        body:JSON.stringify({question,top_k:5,language,answer_format:answerFormat})
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || 'Question failed');
      setAnswer(data);
      setHistory(old=>[{question,found:data.found,time:new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})},...old].slice(0,8));
    } catch(e) { setNotice(e.message || 'Could not get an answer.'); }
    finally { setLoading(false); }
  }

  async function runStudyTool(mode) {
    setStudyMode(mode); setStudyLoading(true); setStudyResult(null);
    try {
      const endpoint = {
        summarize: 'summarize',
        quiz: 'quiz',
        flashcards: 'flashcards',
        questions: 'important-questions'
      }[mode];
      const r = await fetch(`${API}/study/${endpoint}`, {
        method:'POST', headers:{'Content-Type':'application/json',...authHeaders()},
        body:JSON.stringify({document_id:selectedDoc || null, limit: mode==='quiz'?8:10})
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || 'Study tool failed');
      setStudyResult(data);
      setRevealedCards({});
      setQuizAnswers({});
    } catch(e) { setNotice(e.message || 'Could not run study tool.'); }
    finally { setStudyLoading(false); }
  }

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); setNotice('Copied to clipboard.'); }
    catch { setNotice('Clipboard access was blocked by the browser.'); }
  }

  async function deleteDoc(id) {
    try {
      const r = await fetch(`${API}/documents/${id}`,{method:'DELETE',headers:authHeaders()});
      const data = await r.json();
      if(!r.ok) throw new Error(data.detail || 'Delete failed');
      setNotice(data.message); setAnswer(null); await loadDocs(); loadDashboardData();
    } catch(e) { setNotice(e.message); }
  }

  const totalSize = (docs.reduce((s,d)=>s+d.size,0)/1024/1024).toFixed(2);
  return <div className="app-shell">
    <Scene />
    <header className="topbar">
      <a className="brand" href="#"><span className="brand-icon"><Files size={20}/></span><span>Docu<span>Mind</span></span></a>
      <div className="top-center"><span className="live-dot"/> LOCAL WORKSPACE <span className="top-divider"/> DOCUMENT INTELLIGENCE</div>
      <div className="top-right"><span className="secure"><ShieldCheck size={15}/> Local workspace · No sign-in required</span></div>
    </header>


    <main className="main">
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow"><Sparkles size={14}/> AI-POWERED DOCUMENT INTELLIGENCE</div>
          <h1>Your documents.<br/><span>Answers, instantly.</span></h1>
          <p>Upload your knowledge base, ask natural questions, and discover the exact passages that matter — all in one intelligent workspace.</p>
          <div className="hero-pills"><span><Zap size={14}/> Semantic-style search</span><span><ShieldCheck size={14}/> Source references</span><span><Database size={14}/> Local processing</span></div>
        </div>
        <div className="hero-orbit"><div className="orbit-ring ring-one"/><div className="orbit-ring ring-two"/><div className="orbit-core"><BookOpen size={43}/></div><span className="orbit-tag tag-a">PDF</span><span className="orbit-tag tag-b">DOCX</span><span className="orbit-tag tag-c">TXT</span></div>
      </section>

      <section className="stats">
        <div className="stat-card"><div className="stat-icon purple"><Files size={18}/></div><div><strong>{docs.length}</strong><small>Documents indexed</small></div></div>
        <div className="stat-card"><div className="stat-icon cyan"><Database size={18}/></div><div><strong>{totalSize} MB</strong><small>Storage used</small></div></div>
        <div className="stat-card"><div className="stat-icon green"><MessageSquareText size={18}/></div><div><strong>{history.length}</strong><small>Questions this session</small></div></div>
        <div className="stat-card"><div className="stat-icon orange"><ShieldCheck size={18}/></div><div><strong>{health?.retrieval === "qdrant" ? "Qdrant" : "Local"}</strong><small>{health?.retrieval === "qdrant" ? "Semantic RAG active" : "TF-IDF fallback mode"}</small></div></div>
      </section>

      {notice && <div className="notice"><AlertCircle size={16}/><span>{notice}</span><button onClick={()=>setNotice('')}><X size={15}/></button></div>}

      <div className="workspace-grid">
        <section className="panel upload-panel">
          <div className="panel-heading"><div><div className="section-kicker">KNOWLEDGE BASE</div><h2>Upload documents</h2><p>Add files to your searchable library.</p></div><div className="heading-icon"><UploadCloud size={21}/></div></div>
          <div className={`dropzone ${drag?'dragging':''}`} onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);uploadFiles(e.dataTransfer.files)}} onClick={()=>fileInput.current?.click()}>
            <input ref={fileInput} type="file" multiple accept=".pdf,.docx,.txt" hidden onChange={e=>uploadFiles(e.target.files)}/>
            <div className="upload-symbol">{uploading?<LoaderCircle className="spin" size={27}/>:<UploadCloud size={27}/>}</div>
            <strong>{uploading?'Processing your files…':'Drop your files here'}</strong>
            <span>or <b>browse from your device</b></span>
            <small>PDF · DOCX · TXT <i>•</i> Multiple files supported</small>
          </div>
          <div className="privacy-note"><ShieldCheck size={15}/> Your files are processed by your local backend.</div>
          <div className="library-title"><h3>Your library</h3><span>{docs.length} FILES</span></div>
          <div className="doc-list">
            {docs.length===0?<div className="empty-doc"><FileText size={25}/><span>No documents yet</span><small>Upload a file to get started.</small></div>:docs.map(doc=><div className="doc-row" key={doc.id}><div className="file-icon"><FileText size={18}/></div><div className="doc-info"><strong title={doc.filename}>{doc.filename}</strong><small>{doc.pages} {doc.pages===1?'page':'pages'} · {(doc.size/1024).toFixed(0)} KB</small></div><button className="icon-btn" title="Read document pages" onClick={()=>openDocumentReader(doc)}><BookOpen size={16}/></button><button className="icon-btn delete-btn" title="Delete document" onClick={()=>deleteDoc(doc.id)}><Trash2 size={16}/></button></div>)}
          </div>
        </section>

        <section className="panel ask-panel">
          <div className="panel-heading"><div><div className="section-kicker">ASK YOUR KNOWLEDGE BASE</div><h2>Find your answer</h2><p>Ask anything about your uploaded documents.</p></div><div className="heading-icon cyan-bg"><Sparkles size={21}/></div></div>
          <form className="question-form" onSubmit={askQuestion}>
            <label htmlFor="question">YOUR QUESTION</label>
            <div className="question-input"><Search size={19}/><input id="question" value={question} onChange={e=>setQuestion(e.target.value)} placeholder="e.g. What is the main objective of this project?"/><button type="button" className={`mic-btn ${voiceListening ? "listening" : ""}`} onClick={voiceListening?stopVoice:startVoice} title="Ask by voice"><Mic size={16}/></button><button disabled={loading||!question.trim()}>{loading?<LoaderCircle className="spin" size={17}/>:<>Ask <ChevronRight size={16}/></>}</button></div>
            <div className="study-controls" style={{marginTop:12}}>
              <label>ANSWER LANGUAGE <select value={language} onChange={e=>setLanguage(e.target.value)}><option>English</option><option>Kannada</option><option>Hindi</option></select></label>
              <label>ANSWER FORMAT <select value={answerFormat} onChange={e=>setAnswerFormat(e.target.value)}><option>Explain simply</option><option>2-mark answer</option><option>3-mark answer</option><option>4-mark answer</option><option>5-mark answer</option><option>6-mark answer</option><option>8-mark answer</option><option>10-mark answer</option></select></label>
            </div>
            <div className="suggestions"><span>TRY ASKING</span>{['What is the main objective?','Explain the methodology','List the technologies used'].map(q=><button type="button" key={q} onClick={()=>setQuestion(q)}>{q}</button>)}</div>
          </form>
          <div className="answer-area">
            {!answer?<div className="answer-empty"><div className="answer-illustration"><MessageSquareText size={32}/><Sparkles className="sparkle" size={17}/></div><h3>Your answer will appear here</h3><p>Upload documents and ask a question to retrieve relevant information with source references.</p><div className="answer-steps"><span><i>01</i> Upload</span><ChevronRight size={14}/><span><i>02</i> Ask</span><ChevronRight size={14}/><span><i>03</i> Discover</span></div></div>:<div className="answer-result"><div className="answer-label"><span><Sparkles size={15}/> RETRIEVED RESPONSE</span><span className={answer.found?'found':'not-found'}>{answer.found?'SOURCE FOUND':'NO MATCH'}</span></div><div className="answer-tools"><button onClick={speakAnswer}><Volume2 size={14}/> Read aloud</button><button onClick={()=>copyText(answer.answer)}><Copy size={14}/> Copy answer</button></div><div className="answer-text">{answer.answer}</div>{answer.matches?.length>0&&<div className="sources"><h4><BookOpen size={15}/> SOURCE PASSAGES ({answer.matches.length})</h4>{answer.matches.map((m,i)=><div className="source-card" key={i}><div className="source-meta"><strong><FileText size={14}/>{m.filename}</strong><span>{m.page?`Page ${m.page}`:'Document'} · Match {(m.score*100).toFixed(1)}%</span></div><p>{m.excerpt}</p></div>)}</div>}</div>}
          </div>
        </section>
      </div>



      <section className="panel study-panel video-study-panel">
        <div className="panel-heading">
          <div><div className="section-kicker">AI VIDEO LEARNING</div><h2>Upload a lecture and ask questions</h2><p>Convert video speech into timestamped text, then search and study the lecture.</p></div>
          <div className="heading-icon"><Video size={22}/></div>
        </div>
        <div className="video-upload-row">
          <input type="file" accept=".mp4,.mov,.m4v,.webm,.mkv" onChange={e=>setVideoFile(e.target.files?.[0]||null)}/>
          <button onClick={uploadVideo} disabled={!videoFile||videoBusy}>{videoBusy?<LoaderCircle className="spin" size={15}/>:<UploadCloud size={16}/>} Upload video</button>
        </div>
        <p className="study-method">Supported: MP4, MOV, M4V, WEBM and MKV · Maximum 500 MB. Transcription requires FFmpeg and faster-whisper installed on the backend.</p>
        {videos.length>0 && <div className="video-workspace">
          <label>YOUR VIDEOS
            <select value={selectedVideo} onChange={e=>setSelectedVideo(e.target.value)}>
              <option value="">Select a video</option>
              {videos.map(v=><option key={v.id} value={v.id}>{v.filename} · {v.status}</option>)}
            </select>
          </label>
          {selectedVideo && <div className="video-selected">
            {videos.find(v=>v.id===selectedVideo)?.url && <video ref={videoPlayer} controls preload="metadata" src={`http://127.0.0.1:8000${videos.find(v=>v.id===selectedVideo).url}`} />}
            <div className="study-actions">
              <button onClick={transcribeVideo} disabled={videoBusy}>{videoBusy?<LoaderCircle className="spin" size={15}/>:<Captions size={16}/>} Transcribe video</button>
              <button onClick={()=>generateVideoResource('summarize')} disabled={videoBusy||!videoTranscript.length}><Brain size={16}/> AI summary</button>
              <button onClick={()=>generateVideoResource('quiz')} disabled={videoBusy||!videoTranscript.length}><GraduationCap size={16}/> Generate quiz</button>
              <button className="delete-btn" onClick={()=>deleteVideo(selectedVideo)}><Trash2 size={15}/> Delete</button>
            </div>
            <form className="question-form" onSubmit={askVideo}>
              <label>ASK A QUESTION ABOUT THIS VIDEO</label>
              <div className="question-input"><Search size={18}/><input value={videoQuestion} onChange={e=>setVideoQuestion(e.target.value)} placeholder="What does the lecturer explain about…"/><button disabled={videoBusy||!videoQuestion.trim()}>{videoBusy?<LoaderCircle className="spin" size={15}/>:<>Ask video <Send size={15}/></>}</button></div>
            </form>
            {videoAnswer && <div className="answer-result"><div className="answer-label"><span><Sparkles size={14}/> VIDEO ANSWER</span><span className={videoAnswer.found?'found':'not-found'}>{videoAnswer.found?'TRANSCRIPT MATCH':'NO MATCH'}</span></div><div className="answer-text">{videoAnswer.answer}</div>{videoAnswer.matches?.length>0&&<div className="sources"><h4>RELEVANT VIDEO MOMENTS</h4>{videoAnswer.matches.map((m,i)=><button type="button" className="source-card video-time-link" key={i} onClick={()=>{if(videoPlayer.current) videoPlayer.current.currentTime=m.start;videoPlayer.current?.play();}}><strong>{m.start.toFixed(1)}s – {m.end.toFixed(1)}s</strong><p>{m.text}</p></button>)}</div>}</div>}
            {videoSummary && <div className="study-result"><div className="study-result-head"><h3>Video study summary</h3><button onClick={()=>copyText(videoSummary)}><Copy size={14}/> Copy</button></div><div className="study-summary">{videoSummary}</div></div>}
            {videoQuiz && <div className="study-result"><div className="study-result-head"><h3>Video practice quiz</h3><button onClick={()=>copyText(videoQuiz)}><Copy size={14}/> Copy</button></div><pre className="video-quiz-text">{videoQuiz}</pre></div>}
            <div className="video-transcript">
              <div className="study-result-head"><h3>Timestamped transcript</h3><span>{videoTranscript.length} segments</span></div>
              {!videoTranscript.length?<p className="history-empty">Select Transcribe video to create its searchable transcript.</p>:videoTranscript.map((seg,i)=><button className="transcript-line" key={i} onClick={()=>{if(videoPlayer.current){videoPlayer.current.currentTime=seg.start;videoPlayer.current.play();}}}><b>{Math.floor(seg.start/60).toString().padStart(2,'0')}:{Math.floor(seg.start%60).toString().padStart(2,'0')}</b><span>{seg.text}</span><Play size={13}/></button>)}
            </div>
          </div>}
        </div>}
        {!videos.length && <div className="study-empty">No videos uploaded yet. Add an educational video to get started.</div>}
      </section>

      {readerDoc && <section className="panel study-panel">
        <div className="study-result-head"><h3>Document reader · {readerDoc.filename}</h3><button onClick={()=>setReaderDoc(null)}><X size={14}/> Close</button></div>
        <p className="study-method">Extracted page text. Scanned PDF pages are OCR-processed when Tesseract is installed.</p>
        {readerDoc.pages.map((p,i)=><div className="source-card" key={i}><strong>{p.page ? `Page ${p.page}` : 'Document text'}</strong><p style={{whiteSpace:'pre-wrap'}}>{p.text}</p></div>)}
      </section>}

      <section className="panel study-panel">
        <div className="panel-heading">
          <div><div className="section-kicker">AI STUDY WORKSPACE</div><h2>Turn documents into study material</h2><p>Create revision resources from the text in your uploaded files.</p></div>
          <div className="heading-icon"><GraduationCap size={22}/></div>
        </div>
        <div className="study-controls">
          <label htmlFor="study-document">SOURCE DOCUMENT</label>
          <select id="study-document" value={selectedDoc} onChange={e=>setSelectedDoc(e.target.value)}>
            <option value="">All uploaded documents</option>
            {docs.map(doc=><option key={doc.id} value={doc.id}>{doc.filename}</option>)}
          </select>
        </div>
        <div className="study-actions">
          <button className={studyMode==='summarize'?'active':''} onClick={()=>runStudyTool('summarize')} disabled={studyLoading||!docs.length}><Brain size={16}/> Summarize</button>
          <button className={studyMode==='quiz'?'active':''} onClick={()=>runStudyTool('quiz')} disabled={studyLoading||!docs.length}><GraduationCap size={16}/> Practice quiz</button>
          <button className={studyMode==='flashcards'?'active':''} onClick={()=>runStudyTool('flashcards')} disabled={studyLoading||!docs.length}><Layers size={16}/> Flashcards</button>
          <button className={studyMode==='questions'?'active':''} onClick={()=>runStudyTool('questions')} disabled={studyLoading||!docs.length}><FileQuestion size={16}/> Exam questions</button>
        </div>
        <div className="study-output">
          {!studyResult && <div className="study-empty">{studyLoading?<><LoaderCircle className="spin" size={22}/> Preparing study material…</>:<>Choose a study tool above. Results will be based on the text extracted from your documents.</>}</div>}
          {studyResult && studyMode==='summarize' && <div className="study-result"><div className="study-result-head"><h3>Document summary</h3><button onClick={()=>copyText(studyResult.summary)}><Copy size={14}/> Copy</button></div><p className="study-method">{studyResult.method}</p><div className="study-summary">{studyResult.summary}</div><SourceList sources={studyResult.sources}/></div>}
          {studyResult && studyMode==='quiz' && <div className="study-result"><div className="study-result-head"><h3>Practice quiz</h3><span>{studyResult.questions?.length || 0} questions</span></div><p className="study-method">{studyResult.method}</p>{studyResult.questions?.map((q,i)=><div className="quiz-card" key={i}><strong>{i+1}. {q.question}</strong><div className="quiz-options">{q.options.map((option,j)=><label key={j}><input type="radio" name={`quiz-${i}`} checked={quizAnswers[i]===option} onChange={()=>setQuizAnswers(old=>({...old,[i]:option}))}/><span>{option}</span></label>)}</div><button className="reveal-btn" onClick={()=>setRevealedCards(old=>({...old,[i]:!old[i]}))}>{revealedCards[i]?'Hide answer':'Show answer'}</button>{revealedCards[i]&&<div className="quiz-answer">Correct source statement: {q.answer}<small>{q.filename} · {q.page?`Page ${q.page}`:'Document'}</small></div>}</div>)}</div>}
          {studyResult && studyMode==='flashcards' && <div className="study-result"><div className="study-result-head"><h3>Flashcards</h3><span>{studyResult.flashcards?.length || 0} cards</span></div><p className="study-method">{studyResult.method} Select a card to reveal its answer.</p><div className="flashcard-grid">{studyResult.flashcards?.map((card,i)=><button className="flashcard" key={i} onClick={()=>setRevealedCards(old=>({...old,[i]:!old[i]}))}><small>CARD {i+1} · {revealedCards[i]?'ANSWER':'QUESTION'}</small><strong>{revealedCards[i]?card.back:card.front}</strong><span>{card.filename} · {card.page?`Page ${card.page}`:'Document'}</span></button>)}</div></div>}
          {studyResult && studyMode==='questions' && <div className="study-result"><div className="study-result-head"><h3>Important revision questions</h3><button onClick={()=>copyText(studyResult.questions_text || studyResult.questions?.map((q,i)=>`${i+1}. ${q.question}`).join('\\n') || '')}><Copy size={14}/> Copy</button></div><p className="study-method">{studyResult.method}</p>{studyResult.questions_text && <div className="study-summary">{studyResult.questions_text}</div>}{studyResult.questions?.map((q,i)=><div className="exam-question" key={i}><strong>{i+1}. {q.question}</strong><p>{q.context}</p><small>{q.filename} · {q.page?`Page ${q.page}`:'Document'}</small></div>)}</div>}
        </div>
        <div className="study-disclaimer">These study aids are extracted or assembled from your uploaded text. Check the cited source before relying on them; they are not independently verified AI-generated explanations.</div>
      </section>

      <section className="panel study-panel">
        <div className="panel-heading"><div><div className="section-kicker">ADVANCED AI TOOLS</div><h2>Question paper & mock examination</h2><p>Generate exam practice from the selected uploaded documents.</p></div><div className="heading-icon"><FileQuestion size={22}/></div></div>
        <div className="study-actions">
          <button onClick={generatePaper} disabled={!docs.length||paperLoading}>{paperLoading?<LoaderCircle className="spin" size={15}/>:<FileText size={16}/>} Generate question paper</button>
          <button onClick={startMockExam} disabled={!docs.length}><GraduationCap size={16}/> Start mock exam</button>
        </div>
        {paperResult && <div className="study-result"><div className="study-result-head"><h3>Generated question paper</h3><button onClick={()=>copyText(paperResult)}><Copy size={14}/> Copy</button></div><pre style={{whiteSpace:'pre-wrap',fontFamily:'inherit',lineHeight:1.7}}>{paperResult}</pre></div>}
        {mockExam && <div className="study-result"><div className="study-result-head"><h3>{mockExam.title}</h3><span>{mockExam.total} questions</span></div>
          {mockExam.questions.map((q,i)=><div className="quiz-card" key={i}><strong>{i+1}. {q.question}</strong><div className="quiz-options">{q.options.map((o,j)=><label key={j}><input type="radio" name={`mock-${i}`} checked={mockAnswers[i]===o} disabled={!!mockResult} onChange={()=>setMockAnswers(old=>({...old,[i]:o}))}/><span>{o}</span></label>)}</div></div>)}
          {!mockResult ? <button className="reveal-btn" onClick={submitMockExam}>Submit mock exam</button> : <div className="quiz-answer"><strong>Score: {mockResult.score}/{mockResult.total} ({mockResult.percentage}%)</strong>{mockResult.review.map((r,i)=><p key={i}>{i+1}. {r.correct?'Correct':'Incorrect'} — {r.explanation}</p>)}</div>}
        </div>}
      </section>

      <section className="bottom-grid">
        <div className="panel feature-panel"><div className="section-kicker">LEARNING ANALYTICS</div><h3>Your study progress</h3>
          {analytics ? <div className="feature-items"><div><b>{analytics.documents}</b><small>Saved documents</small></div><div><b>{analytics.questions_asked}</b><small>Questions asked</small></div><div><b>{analytics.average_mock_percentage}%</b><small>Average mock score</small></div><div><b>{analytics.completed_tasks}/{analytics.planner_tasks}</b><small>Tasks completed</small></div></div> : <p>Analytics will appear after the backend connects.</p>}
          <button className="reveal-btn" onClick={loadDashboardData}>Refresh analytics</button>
        </div>
        <div className="panel history-panel"><div className="history-head"><div><div className="section-kicker">CONCEPT EXPLORER</div><h3>Knowledge graph</h3></div><Brain size={19}/></div>
          {knowledgeGraph?.nodes?.length ? <div className="feature-items"><p>Concepts extracted from your documents and connected by co-occurrence:</p><div style={{display:'flex',flexWrap:'wrap',gap:8}}>{knowledgeGraph.nodes.map(n=><span key={n.id} style={{padding:'7px 10px',borderRadius:20,background:'rgba(112,92,255,.13)',fontSize:12}}>{n.label} · {n.weight}</span>)}</div><small>{knowledgeGraph.edges.length} concept connections</small></div> : <div className="history-empty">Upload documents to build your concept map.</div>}
        </div>
      </section>

      <section className="panel planner-panel">
        <div className="panel-heading"><div><div className="section-kicker">STAY CONSISTENT</div><h2>Daily study planner</h2><p>Plan small tasks and track what you finish.</p></div><div className="heading-icon"><CalendarDays size={21}/></div></div>
        <form className="planner-form" onSubmit={addPlannerTask}><input value={plannerTask} onChange={e=>setPlannerTask(e.target.value)} placeholder="e.g. Revise Unit 2 for 30 minutes"/><button disabled={!plannerTask.trim()}><Plus size={16}/> Add task</button></form>
        <div className="planner-progress"><span>{plannerTasks.filter(t=>t.done).length} of {plannerTasks.length} tasks completed</span><div><i style={{width:`${plannerTasks.length?plannerTasks.filter(t=>t.done).length/plannerTasks.length*100:0}%`}}/></div></div>
        <div className="planner-list">{plannerTasks.length===0?<p className="history-empty">Your study tasks will appear here.</p>:plannerTasks.map(task=><div className={`planner-task ${task.done?'completed':''}`} key={task.id}><button className="task-check" onClick={()=>togglePlannerTask(task.id)}>{task.done?<Check size={14}/>:null}</button><span>{task.text}</span><button className="task-remove" onClick={()=>removePlannerTask(task.id)}><X size={14}/></button></div>)}</div>
        <small className="study-disclaimer">Planner tasks are saved in this browser on this device.</small>
      </section>

      <section className="bottom-grid">
        <div className="panel feature-panel"><div className="section-kicker">BUILT FOR BETTER DISCOVERY</div><h3>Everything connected to your knowledge.</h3><div className="feature-items"><div><span className="feature-icon"><Search size={17}/></span><b>Relevant retrieval</b><small>Find matching passages across your uploaded files.</small></div><div><span className="feature-icon"><ShieldCheck size={17}/></span><b>Traceable sources</b><small>See which document and page supports the result.</small></div><div><span className="feature-icon"><Zap size={17}/></span><b>Fast local workflow</b><small>Process and search files on your own machine.</small></div></div></div>
        <div className="panel history-panel"><div className="history-head"><div><div className="section-kicker">RECENT ACTIVITY</div><h3>Question history</h3></div><Clock3 size={19}/></div>{history.length===0?<div className="history-empty">Your recent questions will show up here.</div>:history.map((h,i)=><button className="history-row" key={i} onClick={()=>setQuestion(h.question)}><span className="history-bullet"/><span>{h.question}</span><small>{h.time}</small></button>)}</div>
      </section>
      <footer><span>DOCUMIND <i>•</i> DOCUMENT INTELLIGENCE WORKSPACE</span><span>Built with React, Three.js & FastAPI</span></footer>
    </main>
  </div>;
}

function SourceList({sources=[]}) {
  if (!sources.length) return null;
  return <div className="study-sources"><strong>Source references</strong>{sources.map((s,i)=><span key={i}>{s.filename} · {s.page?`Page ${s.page}`:'Document'}</span>)}</div>;
}
