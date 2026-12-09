import CommishAPI
import Foundation

/// The NFL mock draft's words, the app's own until the web's draft table (Lane 314) is generated into
/// Words: the setup, the order, the room, the trade sheet and the grades. Teams are their codes in
/// plain text (the API answers no names, and no logos or marks are drawn).
public enum NFLDraftWords {
    public static let door = "NFL mock draft"
    public static let doorAside = "Run real NFL teams through the April draft, trades and the cap included."
    public static let setupTitle = "NFL mock draft"
    public static let setupAside =
        "Run one team or all 32. The computer runs the rest and answers your trades as its front office would."
    public static let teams = "Your teams"
    public static let allTeams = "All 32"
    public static let rounds = "Rounds"
    public static let speed = "Computer picks"
    public static let instant = "All at once"
    public static let paced = "One at a time"
    public static let start = "Start the draft"
    public static let chooseATeam = "Choose a team to run, or all 32."
    public static let saved = "Your drafts"
    public static let open = "Open"
    public static let unreachable = "The draft could not be reached. Try again."
    public static let notOpen = "The NFL mock draft is not open yet."

    public static let order = "The order"
    public static let pick = "Pick"
    public static let round = "Rd"
    public static let team = "Team"
    public static let from = "From"
    public static let note = "Note"
    public static let compPick = "Comp pick"
    public static let final = "Final"
    public static let notFinal = "Not final. It moves with each week's results."
    public static let fallbacks = "Running on a fallback"

    public static let draftDone = "The draft is done"
    public static let runToYourPick = "Run to your pick"
    public static let nextPick = "Next pick"
    public static let runToTheEnd = "Run to the end"
    public static let tapToDraft = "Tap a player, then draft him."
    public static let draftAPlayer = "Draft a player"
    public static let trade = "Trade"
    public static let seeGrades = "See the grades"
    public static let rank = "Rank"
    public static let player = "Player"
    public static let position = "Pos"
    public static let school = "School"
    public static let need = "Need"
    public static let needs = "Needs"
    public static let capRoom = "Cap room"
    public static let picksSoFar = "Picks so far"
    public static let showMore = "Show more"
    public static let offers = "Offers to you"
    public static let accept = "Accept"
    public static let decline = "Decline"
    public static let theyGive = "They give"
    public static let theyGet = "They get"
    public static let basis = "Points: 1 point is $1M of on-field value in the league year."

    public static let tradeWith = "Trade with"
    public static let youGive = "You give"
    public static let youGet = "You get"
    public static let nothingToTrade = "No picks or players to trade."
    public static let picksHead = "Picks"
    public static let playersHead = "Players"
    public static let noCapHit = "No cap hit"
    public static let chooseBothSides = "Choose something on each side."
    public static let legal = "Legal under the cap and the trade rules"
    public static let send = "Send the offer"
    public static let accepted = "Accepted"
    public static let declined = "Declined"
    public static let theirCounter = "Their counter"
    public static let takeCounter = "Take their counter"
    public static let close = "Close"
    public static let previewBasis =
        "The balance is in a neutral count, no needs and an average window. Their answer comes only when you send."

    public static let grades = "Grades"
    public static let picksPart = "Picks"
    public static let tradesPart = "Trades"
    public static let capPart = "Cap"
    public static let rosterValue = "Roster value, 3 seasons"
    public static let capChange = "Cap room"
    public static let vsSlot = "Vs slot"
    public static let grade = "Grade"
    public static let ownCount = "Their count"
    public static let neutral = "Neutral"
    public static let gradesBasis =
        "Each letter is where this draft sits among 200 computer drafts of the team from the same order."
    public static let gradesNotYet = "The grades come once your last pick is made."

    /// "2027 draft order".
    public static func orderTitle(_ year: Int) -> String {
        "\(year) draft order"
    }

    /// "Version 2027-20261209T0500Z": the pack the order and a draft run on.
    public static func version(_ version: String) -> String {
        "Version \(version)"
    }

    /// "Tie broken by strength of schedule".
    public static func tieBroken(_ how: String) -> String {
        "Tie broken by \(how)"
    }

    /// "Pick 6, CHI on the clock".
    public static func onClock(overall: Int, team: String) -> String {
        "Pick \(overall), \(team) on the clock"
    }

    /// "Pick 6, your pick for CHI".
    public static func yourPick(overall: Int, team: String) -> String {
        "Pick \(overall), your pick for \(team)"
    }

    /// "Draft Cole Easterly".
    public static func draft(_ name: String) -> String {
        "Draft \(name)"
    }

    /// "CHI, 2 rounds, done" or "CHI, 2 rounds, at pick 6".
    public static func savedLine(teams: [String], rounds: Int, at overall: Int?) -> String {
        let who = teams.count >= 32 ? allTeams : teams.joined(separator: " ")
        let state = overall.map { "at pick \($0)" } ?? "done"
        return "\(who), \(Formatting.plural(rounds, "round")), \(state)"
    }

    /// "DAL offers" over a computer's offer.
    public static func offerFrom(_ team: String) -> String {
        "\(team) offers"
    }

    /// "Neutral balance +4.6": what the member gains in the neutral count.
    public static func balance(_ points: Double) -> String {
        "Neutral balance \(Formatting.signed(points))"
    }

    /// "Better than 88 of 100 computer drafts of CHI".
    public static func percentile(_ value: Double, team: String) -> String {
        "Better than \(Formatting.fixed(value, 0)) of 100 computer drafts of \(team)"
    }

    /// "$81.0M", "−$3.0M": dollars of cap in millions, the minus as Formatting writes it.
    public static func millions(_ dollars: Int64) -> String {
        let text = "$\(Formatting.fixed(Double(abs(dollars)) / 1_000_000))M"
        return dollars < 0 ? "\(Formatting.minus)\(text)" : text
    }

    /// "+$2.6M", "−$2.6M": a change in cap room.
    public static func signedMillions(_ dollars: Int64) -> String {
        dollars < 0 ? millions(dollars) : "+\(millions(dollars))"
    }

    /// "2028 1st, KC": a pick by its draft, round and the team it started with; "comp" for a
    /// compensatory pick; "2027 1st, CHI, No. 6" once its place in this draft's order is known.
    public static func pickLabel(season: Int, round: Int, team: String, comp: Bool, overall: Int? = nil) -> String {
        let base = "\(season) \(Formatting.ordinal(round))\(comp ? " comp" : ""), \(team)"
        return overall.map { "\(base), No. \($0)" } ?? base
    }

    /// "WR, 27": a veteran's position and age, the age left off where the pack has none.
    public static func playerLine(position: String, age: Double?) -> String {
        age.map { "\(position), \(Int($0))" } ?? position
    }

    /// "Cap hit 2027 $15.0M, 2028 $15.0M, 2029 $15.0M": a player's cap number each season he is under
    /// contract, in the order the draft reads its seasons.
    public static func capHits(_ hits: [(season: Int, dollars: Int64)]) -> String {
        let seasons = hits.filter { $0.dollars != 0 }.map { "\($0.season) \(millions($0.dollars))" }
        return seasons.isEmpty ? noCapHit : "Cap hit \(seasons.joined(separator: ", "))"
    }

    /// "$18.0M dead money if traded": the signing bonus still to count, which a trade leaves on the cap.
    public static func deadMoney(_ dollars: Int64) -> String {
        "\(millions(dollars)) dead money if traded"
    }

    /// "Cap room 2027 $42.5M".
    public static func capRoom(season: Int, dollars: Int64) -> String {
        "\(capRoom) \(season) \(millions(dollars))"
    }

    /// "High", "Medium", "Low".
    public static func level(_ level: Components.Schemas.NFLDraftNeedLevel) -> String {
        switch level.value1 {
        case .high: "High"
        case .medium: "Medium"
        case .low: "Low"
        case nil: level.value2 ?? ""
        }
    }

    /// "QB High": a need as its pill reads.
    public static func need(position: String, level: Components.Schemas.NFLDraftNeedLevel) -> String {
        "\(position) \(Self.level(level))"
    }
}
