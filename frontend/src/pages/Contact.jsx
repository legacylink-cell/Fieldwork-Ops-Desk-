import { PageHero } from "@/components/site/Bits";
import { BookCall } from "@/components/site/BookCall";
import { ContactForm } from "@/components/site/ContactForm";
import { PhoneLink, EmailLink } from "@/components/site/ContactLinks";

export default function Contact() {
  return (
    <div data-testid="contact-page">
      <PageHero n="06" label="Contact" testid="contact-hero"
        title={<>Book a 20-minute discovery call. <em className="font-normal">No slides.</em></>}
        intro="Tell us what's taking too long. We'll come back with questions, a rough number and whether we're the right people for it." />
      <section className="wrap grid grid-cols-1 lg:grid-cols-12 gap-12">
        <div className="lg:col-span-7"><ContactForm prefix="contact" /></div>
        <aside className="lg:col-span-4 lg:col-start-9 border-t border-ink pt-6" data-testid="contact-aside">
          <p className="kicker-accent">Call or email</p>
          <div className="mt-4 flex flex-col gap-3 text-lg font-medium">
            <PhoneLink testid="contact-phone-link" className="link-u w-fit" />
            <EmailLink testid="contact-email-link" className="link-u w-fit" />
          </div>
          <p className="kicker-accent mt-10">What happens next</p>
          <ol className="mt-4">
            {["We read every message ourselves.", "We aim to reply within two business days, with two or three questions and a time for a call.", "On the call we look at your numbers together. If we're not a fit, we'll say so."].map((t, i) => (
              <li key={t} className="py-4 border-b border-rule flex gap-4"><span className="figure text-vermilion text-sm">{String(i + 1).padStart(2, "0")}</span><span className="text-ink-2">{t}</span></li>
            ))}
          </ol>
        </aside>
      </section>
      <section className="wrap mt-20" data-testid="contact-book-section">
        <div className="pt-6 rule-ink grid grid-cols-1 lg:grid-cols-12 gap-8 items-end">
          <div className="lg:col-span-8">
            <p className="kicker-accent">Rather talk it through?</p>
            <h2 className="display text-4xl sm:text-5xl mt-2">Or pick a time that suits you.</h2>
            <p className="mt-4 max-w-2xl text-ink-2">A 20-minute discovery call on video with the person who'd do the work. Bring one task that eats your week.</p>
          </div>
          <div className="lg:col-span-4 lg:justify-self-end">
            <BookCall className="btn-accent" testid="contact-book-call-cta">Book a 20-minute discovery call</BookCall>
          </div>
        </div>
      </section>
    </div>
  );
}
