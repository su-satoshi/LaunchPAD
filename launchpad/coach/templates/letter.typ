// LaunchPAD cover letter
#let d = json(sys.inputs.at("data", default: "data.json"))
#set document(title: d.name + " - Cover letter", author: d.name)
#set page(paper: "a4", margin: (x: 2.2cm, y: 2cm))
#set text(font: ("Libertinus Serif", "New Computer Modern"), size: 11pt, lang: "en", region: "au")
#set par(justify: false, leading: 0.65em, spacing: 1.1em)

#text(size: 16pt, weight: "bold", d.name) \
#text(size: 9.5pt, d.contacts.join("  |  "))
#v(1.2em)
#d.date
#v(0.6em)
#d.recipient
#v(0.6em)
#for p in d.paragraphs [ #p #parbreak() ]
#v(0.4em)
Kind regards, \
#d.name
