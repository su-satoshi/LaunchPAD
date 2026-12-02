// LaunchPAD resume: single column, real text, standard headings (reads cleanly in applicant-tracking systems).
#let d = json(sys.inputs.at("data", default: "data.json"))
#set document(title: d.name + " - Resume", author: d.name)
#set page(paper: "a4", margin: (x: 1.6cm, y: 1.4cm))
#set text(font: ("Libertinus Serif", "New Computer Modern"), size: 10pt, lang: "en", region: "au")
#set par(justify: false, leading: 0.5em)
#show link: set text(fill: rgb("#1a4d8f"))

#let section(title) = {
  v(0.55em)
  text(size: 11pt, weight: "bold", fill: rgb("#1a4d8f"), upper(title))
  v(-0.6em)
  line(length: 100%, stroke: 0.6pt + rgb("#1a4d8f"))
  v(-0.15em)
}
#let entry(left-top, right-top, left-bottom, right-bottom, bullets) = {
  grid(columns: (1fr, auto), row-gutter: 0.35em,
    text(weight: "bold", left-top), align(right, right-top),
    emph(left-bottom), align(right, text(size: 9pt, right-bottom)))
  if bullets.len() > 0 {
    v(-0.1em)
    list(indent: 0.6em, body-indent: 0.4em, spacing: 0.4em, ..bullets)
  }
  v(0.25em)
}

#align(center)[
  #text(size: 20pt, weight: "bold", d.name) \
  #v(-0.3em)
  #text(size: 9.5pt, d.contacts.join("  |  "))
]

#if d.summary != "" [
  #section("Summary")
  #d.summary
]
#if d.experience.len() > 0 [
  #section("Experience")
  #for e in d.experience { entry(e.title, e.dates, e.company, e.location, e.highlights) }
]
#if d.projects.len() > 0 [
  #section("Projects")
  #for p in d.projects { entry(p.name, "", p.description, "", p.highlights) }
]
#if d.education.len() > 0 [
  #section("Education")
  #for e in d.education { entry(e.degree, e.dates, e.institution, e.location, e.notes) }
]
#if d.certifications.len() > 0 [
  #section("Certifications")
  #list(spacing: 0.4em, ..d.certifications)
]
#if d.skills.len() > 0 [
  #section("Skills")
  #for s in d.skills [ *#s.label:* #s.items \ ]
]
#if d.volunteering.len() > 0 [
  #section("Volunteering")
  #for e in d.volunteering { entry(e.title, e.dates, e.company, "", e.highlights) }
]
