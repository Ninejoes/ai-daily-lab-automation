# AI Daily Lab — Facebook-Only AI News, Tools & Anti-Spam Comment Responder

Automated publishing and smart comment engagement engine for the **AI Daily Lab** Facebook Page.

## Features
- **3 Non-Spam Daily Facebook Slots (Asia/Bangkok)**:
  - `09:00 ICT`: Morning AI News Photo Card (`1080x1350`) with real article photography & Thai analysis
  - `14:00 ICT`: Afternoon Practical AI Prompt / Tool Card (`1080x1350`)
  - `20:00 ICT`: Evening AI Trend Explainer Reel (`1080x1920` dark-tech motion reel + Thai voiceover)
- **Strict Zero-Duplicate Guarantee**:
  - Persists every published topic, normalized key, and URL in `history/posted_items.json` (auto-committed to Git after each run)
  - Also inspects live Facebook Page `/posts` and `/video_reels` before picking any topic
- **Anti-Spam AI Comment Responder**:
  - Polls new comments every 30 minutes (`08:30–23:30 ICT`)
  - Ignores Page self-comments, links/gambling/scam spam, already-replied threads, and stores handled `comment_id` values in `history/replied_comments.json`
  - Uses Gemini to generate unique, natural Thai replies (max 5 replies/run with spacing) so responses never look robotic or repetitive
