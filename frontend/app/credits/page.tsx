import Link from "next/link";

export default function Credits() {
  return <main className="credits-page"><section className="panel detail-panel">
    <Link className="button button-ghost back-button" href="/">← Scout</Link>
    <h1>Design credits</h1>
    <ul>
      <li><a href="https://www.flaticon.com/free-icon/customer-service_5007392">Customer service icon by adriansyah from Flaticon</a></li>
      <li><a href="https://www.flaticon.com/free-icon/phone-call_126509">Phone call icon by Gregor Cresnar from Flaticon</a></li>
      <li><a href="https://www.flaticon.com/free-icon/video-call_6070608">Video call icon by Vector Stall from Flaticon</a></li>
      <li><a href="https://uiverse.io/satyamchaudharydev/rude-wolverine-24">Button motion adapted from satyamchaudharydev on Uiverse</a></li>
      <li><a href="https://lucide.dev/">Interface icons from Lucide</a></li>
    </ul>
  </section></main>;
}
