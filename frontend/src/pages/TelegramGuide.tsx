import { useEffect, useState } from 'react'
import { CheckCheck, Mic, Play } from 'lucide-react'
import { useI18n } from '../i18n'

export function TelegramLogo() {
  return <img src="/telegram-logo.svg" className="tg-logo" width="21" height="21" alt="" />
}

const guides = {
  en: {
    title: 'How to report on Telegram',
    botSub: 'bot',
    example: 'Interactive walkthrough',
    play: 'Play walkthrough',
    pause: 'Pause',
    inputPlaceholder: 'Message or hold mic...',
    steps: [
      {
        title: 'Open the bot',
        detail: 'Tap Start, then tap Report an issue from the welcome menu.',
        user: '/start',
        bot: 'Welcome to CityCare Indore. Report a sanitation issue by text or voice note, or track a ticket.',
        buttons: ['Report an issue', 'Track a ticket'],
        tapIndex: 0,
        voice: false,
      },
      {
        title: 'Pick language & zone',
        detail: 'Select English, Hindi, or Hinglish and choose an optional synthetic zone.',
        user: 'English · CW-01',
        bot: 'Select complaint language & synthetic pilot zone (CW-01 to CW-04):',
        buttons: ['CW-01 · Sector 1', 'Skip zone'],
        tapIndex: 0,
        voice: false,
      },
      {
        title: 'Send voice or text',
        detail: 'Type your complaint or send a voice note — OpenAI transcribes it and asks you to confirm.',
        user: '0:07 · Voice note',
        bot: 'Transcribed: "Blocked drain near Sector 1 market entrance." Submit this?',
        buttons: ['Confirm & Submit', 'Send again'],
        tapIndex: 0,
        voice: true,
      },
      {
        title: 'Get instant receipt',
        detail: 'Save your Ticket ID and Tracking Key to track status in Telegram or on the website.',
        user: 'Confirm & Submit',
        bot: 'Registered · Ticket ID: CCG-4001\nStatus: queued · Key saved',
        buttons: ['Track CCG-4001'],
        tapIndex: 0,
        voice: false,
      },
    ],
  },
  hi: {
    title: 'Telegram पर शिकायत कैसे दर्ज करें',
    botSub: 'बॉट',
    example: 'इंटरैक्टिव डेमो',
    play: 'डेमो चलाएँ',
    pause: 'रोकें',
    inputPlaceholder: 'संदेश या माइक दबाएँ...',
    steps: [
      {
        title: 'बॉट खोलें',
        detail: 'Start दबाएँ, फिर स्वागत मेनू से शिकायत दर्ज करें चुनें।',
        user: '/start',
        bot: 'CityCare इंदौर में स्वागत है। टेक्स्ट या वॉइस नोट से शिकायत दर्ज करें या टिकट ट्रैक करें।',
        buttons: ['शिकायत दर्ज करें', 'टिकट ट्रैक करें'],
        tapIndex: 0,
        voice: false,
      },
      {
        title: 'भाषा और क्षेत्र चुनें',
        detail: 'हिंदी, अंग्रेज़ी या हिंग्लिश चुनें और वैकल्पिक सिंथेटिक क्षेत्र चुनें।',
        user: 'हिंदी · CW-01',
        bot: 'शिकायत की भाषा और काल्पनिक पायलट क्षेत्र (CW-01–CW-04) चुनें:',
        buttons: ['CW-01 · सेक्टर 1', 'छोड़ें'],
        tapIndex: 0,
        voice: false,
      },
      {
        title: 'वॉइस या टेक्स्ट भेजें',
        detail: 'शिकायत लिखें या वॉइस नोट भेजें — OpenAI इसे टेक्स्ट में बदलकर पुष्टि पूछेगा।',
        user: '0:07 · वॉइस नोट',
        bot: 'लिखा गया: "सेक्टर 1 बाज़ार के पास नाली बंद है।" दर्ज करें?',
        buttons: ['पुष्टि करें और दर्ज करें', 'दोबारा भेजें'],
        tapIndex: 0,
        voice: true,
      },
      {
        title: 'तुरंत रसीद पाएँ',
        detail: 'Telegram या वेबसाइट पर स्थिति देखने के लिए टिकट ID और ट्रैकिंग कुंजी सहेजें।',
        user: 'पुष्टि करें और दर्ज करें',
        bot: 'दर्ज हो गई · टिकट ID: CCG-4001\nस्थिति: कतार में · कुंजी सुरक्षित',
        buttons: ['CCG-4001 ट्रैक करें'],
        tapIndex: 0,
        voice: false,
      },
    ],
  },
} as const

export function TelegramGuide() {
  const { lang } = useI18n()
  const guide = guides[lang]
  const [step, setStep] = useState(0)
  const last = guide.steps.length - 1
  const current = guide.steps[step]

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setStep(prev => (prev === last ? 0 : prev + 1))
    }, 4200)
    return () => window.clearTimeout(timer)
  }, [step, last])

  return <section className="shell tg-guide" aria-labelledby="tg-guide-heading">
    <div className="tg-guide-text">
      <h2 id="tg-guide-heading">{guide.title}</h2>
      <ol>
        {guide.steps.map((item, i) => (
          <li key={item.title}>
            <button type="button" aria-pressed={step === i}
              onClick={() => setStep(i)}>
              <b>{i + 1}</b>{item.title}
            </button>
            <p>{item.detail}</p>
          </li>
        ))}
      </ol>
    </div>
    <div className="tg-demo">
      <div className="tg-phone" aria-live="off">
        <div className="tg-phone-notch" aria-hidden="true"><span /></div>
        <div className="tg-phone-head">
          <TelegramLogo />
          <div className="tg-phone-title">
            <strong>CityCare Indore</strong>
            <span>{guide.botSub} · {step + 1}/{guide.steps.length}</span>
          </div>
        </div>
        <div className="tg-chat-body" key={step}>
          <div className={`tg-msg tg-msg-out ${current.voice ? 'tg-msg-voice' : ''}`}>
            {current.voice ? (
              <div className="tg-voice-row">
                <span className="tg-voice-play" aria-hidden="true"><Play size={10} fill="currentColor" /></span>
                <span className="tg-voice-bars" aria-hidden="true">
                  <i /><i /><i /><i /><i /><i /><i /><i /><i /><i />
                </span>
                <span className="tg-voice-time"><Mic size={11} aria-hidden="true" /> {current.user}</span>
              </div>
            ) : (
              <span>{current.user}</span>
            )}
            <CheckCheck size={13} className="tg-ticks" aria-hidden="true" />
          </div>
          <div className="tg-msg tg-msg-in">{current.bot}</div>
          <div className="tg-kb">
            {current.buttons.map((btnLabel, idx) => (
              <div key={btnLabel} className={`tg-kb-btn ${idx === current.tapIndex ? 'tg-kb-target' : ''}`}>
                <span>{btnLabel}</span>
                {idx === current.tapIndex && <span className="tg-tap-ring" aria-hidden="true" />}
              </div>
            ))}
          </div>
        </div>
        <div className="tg-phone-bar" aria-hidden="true">
          <span>{guide.inputPlaceholder}</span>
          <Mic size={15} />
        </div>
      </div>
    </div>
  </section>
}
