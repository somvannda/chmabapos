import { useEffect, useRef, useState } from "react";
import { Check, FolderOpen, Send } from "lucide-react";
import { api } from "../api";

// Publishes hand-picked posts to the public Telegram channel, as the bot.
// Nothing is sent until the admin has seen every text and confirmed.

const PANEL = "rounded-2xl border border-[#e9e9ef] bg-white";
const SENT_KEY = "chmaba.channel_posts_sent";
const MAX_VIDEO = 30 * 1024 * 1024;
const PAUSE_MS = 3200; // Telegram allows about 20 posts a minute in a channel.

const readSent = () => { try { return JSON.parse(localStorage.getItem(SENT_KEY)) || {}; } catch { return {}; } };
const saveSent = (sent) => { try { localStorage.setItem(SENT_KEY, JSON.stringify(sent)); } catch { /* private window */ } };
const pathOf = (file) => (file.webkitRelativePath || file.name).split("/").slice(file.webkitRelativePath ? 1 : 0).join("/");

/** Posts from a chosen folder: posts.json decides, otherwise every MP4 by name. */
async function readFolder(list) {
  const files = new Map([...list].map((file) => [pathOf(file), file]));
  const plan = files.get("posts.json");
  let posts;
  if (plan) {
    const rows = JSON.parse(await plan.text());
    if (!Array.isArray(rows)) throw new Error("posts.json is not a list of posts.");
    posts = rows.map((row) => ({ text: String(row.text || ""), path: row.video || null }));
  } else {
    posts = [...files.keys()].filter((path) => /\.mp4$/i.test(path)).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
      .map((path) => ({ path, text: path.split("/").pop().replace(/\.mp4$/i, "").replace(/^\d+\s*/, "") }));
  }
  if (posts.length === 0) throw new Error("There is no MP4 video in this folder.");
  return posts.map((post) => {
    const file = post.path ? files.get(post.path) : null;
    if (post.path && !file) throw new Error(`The folder has no file "${post.path}".`);
    if (file && file.size > MAX_VIDEO) throw new Error(`"${post.path}" is larger than 30 MB.`);
    return { ...post, file, key: file ? `${post.path}:${file.size}` : `text:${post.text}` };
  });
}

/** Telegram draws the frame at the right shape only when it is told the size. */
function videoSize(file) {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const url = URL.createObjectURL(file);
    const done = (value) => { URL.revokeObjectURL(url); resolve(value); };
    video.preload = "metadata";
    video.onloadedmetadata = () => done({ width: video.videoWidth, height: video.videoHeight, duration: Math.round(video.duration) || undefined });
    video.onerror = () => done({});
    video.src = url;
  });
}

export function ChannelPosts({ token, notify, ui }) {
  const { Badge, Button, Modal } = ui;
  const [channel, setChannel] = useState(null);
  const [posts, setPosts] = useState([]);
  const [sent, setSent] = useState(readSent);
  const [silent, setSilent] = useState(true);
  const [asking, setAsking] = useState(false);
  const [sending, setSending] = useState(null);
  const [error, setError] = useState("");
  const inputRef = useRef(null);
  const stopRef = useRef(false);
  // The access token is renewed while a long list is being sent.
  const tokenRef = useRef(token);
  tokenRef.current = token;

  useEffect(() => {
    api.adminChannel(tokenRef.current).then(setChannel).catch((requestError) => setError(requestError.message || "Could not check the channel"));
    return () => { stopRef.current = true; };
  }, []);
  useEffect(() => {
    if (sending === null) return undefined;
    const warn = (event) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [sending]);

  const choose = async (event) => {
    const list = event.target.files;
    setError("");
    try {
      if (list?.length) setPosts(await readFolder(list));
    } catch (readError) {
      setPosts([]);
      setError(readError.message || "Could not read this folder");
    }
    event.target.value = "";
  };

  const waiting = posts.filter((post) => !sent[post.key]);
  const empty = waiting.some((post) => !post.text.trim());
  const send = async () => {
    setAsking(false);
    setError("");
    stopRef.current = false;
    let done = 0;
    for (const post of waiting) {
      if (stopRef.current) break;
      setSending(post.key);
      try {
        const size = post.file ? await videoSize(post.file) : {};
        const reply = await api.adminPostToChannel(tokenRef.current, { text: post.text.trim(), silent, video: post.file, ...size });
        const next = { ...readSent(), [post.key]: reply.url };
        saveSent(next);
        setSent(next);
        done += 1;
      } catch (requestError) {
        setError(`Stopped at "${post.text.split("\n")[0]}". ${requestError.message || "The post was not sent."}`);
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, PAUSE_MS));
    }
    setSending(null);
    if (done) notify(`${done} ${done === 1 ? "post is" : "posts are"} in the channel`);
  };
  const again = () => {
    const next = { ...sent };
    posts.forEach((post) => { delete next[post.key]; });
    saveSent(next);
    setSent(next);
  };

  return (
    <>
      <section className={`${PANEL} mt-4 p-4 sm:mt-5 sm:p-5`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1 basis-[260px]">
            <h3 className="flex flex-wrap items-center gap-2 text-sm font-extrabold">Post to your public channel {channel && <Badge tone={channel.ready ? "green" : "red"}>{channel.channel}</Badge>}</h3>
            <p className="mt-1 text-xs leading-5 text-[#777883]">Your bot publishes these posts. Anyone can read them, so check every text. Alerts, sales and customer details never go here.</p>
            {channel?.problem && <p className="mt-2 text-xs font-semibold text-[#8a6a1f]">{channel.problem}</p>}
          </div>
          <input ref={inputRef} type="file" webkitdirectory="" multiple hidden onChange={choose} data-testid="channel-folder" />
          <Button variant={posts.length ? "outline" : "primary"} disabled={sending !== null} onClick={() => inputRef.current?.click()}><FolderOpen size={15} /> {posts.length ? "Choose another folder" : "Choose a folder"}</Button>
        </div>
        {error && <p role="alert" className="mt-3 break-words rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs leading-5 text-[#c2564b]">{error}</p>}
      </section>
      {posts.length > 0 && (
        <section className={`${PANEL} mt-4 overflow-hidden`}>
          <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-[#f0f0f3] bg-white px-4 py-3 sm:px-5">
            <p aria-live="polite" className="text-xs font-bold">{posts.length - waiting.length} of {posts.length} posted</p>
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" checked={silent} disabled={sending !== null} onChange={() => setSilent(!silent)} className="h-4 w-4 accent-[#6957f5]" /> Post without sound</label>
              {sending !== null ? <Button variant="outline" size="sm" onClick={() => { stopRef.current = true; }}>Stop after this one</Button>
                : waiting.length ? <Button size="sm" disabled={!channel?.ready || empty} onClick={() => setAsking(true)}><Send size={14} /> Post {waiting.length} to the channel</Button>
                  : <Button variant="outline" size="sm" onClick={again}>Post them again</Button>}
            </div>
          </div>
          <ol className="divide-y divide-[#f0f0f3]">
            {posts.map((post, index) => (
              <li key={post.key} className={`flex items-start gap-3 px-4 py-3 sm:px-5 ${post.file ? "" : "bg-[#f8f7ff]"}`}>
                <span className="w-6 shrink-0 pt-2 text-xs font-semibold text-[#92939d]">{index + 1}</span>
                <div className="min-w-0 flex-1">
                  <textarea aria-label={`Text of post ${index + 1}`} rows={post.text.split("\n").length} maxLength={post.file ? 1024 : 4096} value={post.text} disabled={sending !== null || Boolean(sent[post.key])} onChange={(event) => setPosts(posts.map((item, position) => (position === index ? { ...item, text: event.target.value } : item)))} className="w-full resize-y rounded-xl border border-transparent bg-transparent px-2 py-1.5 text-base leading-6 text-[#292a31] outline-none hover:border-[#dfdfe8] focus:border-[#887bf3] focus:bg-white disabled:hover:border-transparent sm:text-sm" />
                  <p className="truncate px-2 text-xs text-[#92939d]">{post.path || "Text only"}</p>
                </div>
                <span className="shrink-0 pt-2 text-xs font-bold">{sent[post.key] ? <a href={sent[post.key]} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#4f8b32]"><Check size={13} /> Posted</a> : sending === post.key ? <span className="text-[#6957f5]">Sending...</span> : null}</span>
              </li>
            ))}
          </ol>
        </section>
      )}
      <Modal open={asking} title={`Post ${waiting.length} to ${channel?.channel}?`} onClose={() => setAsking(false)} width="max-w-md">
        <p className="text-sm leading-6 text-[#4d4e57]">Everyone who opens the channel can see them. {silent ? "Phones will not ring." : "Followers get a notification for each post."} This takes about {Math.max(1, Math.ceil(waiting.length / 10))} minutes. Keep this page open.</p>
        <div className="mt-5 flex justify-end gap-2"><Button variant="outline" onClick={() => setAsking(false)}>Cancel</Button><Button onClick={send}>Post now</Button></div>
      </Modal>
    </>
  );
}
