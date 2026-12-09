package app.trycommish.core.nfldraft

import app.trycommish.api.models.NFLDraftAsset
import app.trycommish.api.models.NFLDraftNeedLevel
import java.math.BigDecimal
import java.math.RoundingMode
import java.util.Locale
import kotlin.math.abs

/**
 * The NFL mock draft's words (design §10), one table for every screen of the feature. The web's word table for
 * the draft (Lane 314) is not on main yet; when it lands in shared/words these move to the generated Words.
 * No em dash, no semicolon, no trading word: the app's copy guard reads every literal here.
 */
object NflDraftWords {
    val title = "NFL mock draft"
    val entry = "NFL mock draft"
    val entryNote = "Run the real draft order for one club or all 32, trades and grades included."
    val teams = "Your clubs"
    val club = "Club"
    val allTeams = "All 32"
    val rounds = "Rounds"
    val speed = "Computer picks"
    val instant = "Instant"
    val paced = "One at a time"
    val start = "Start the draft"
    val chooseTeam = "Choose at least one club to run."
    val saved = "Your drafts"
    val savedNone = "Drafts you run signed in are saved here."
    val theOrder = "The order"
    val orderTitle = "Draft order"
    val orderFinal = "Final order"
    val orderNotFinal = "Not final. It moves with each week's results."
    val tieBroken = "tie broken by"
    val comp = "comp"
    val from = "from"
    val fromClub = "From"
    val unreachable = "The draft could not be reached. Try again."
    val close = "Leave the draft"

    val onClock = "On the clock"
    val yourPick = "Your pick"
    val pick = "Pick"
    val roundOf = "Round"
    val of = "of"
    val asOf = "As of"
    val asOfLower = "as of"
    val done = "Done"
    val picksMade = "picks made"
    val capSpace = "Cap space"
    val needs = "Needs"
    val board = "Board"
    val boardRank = "Rk"
    val prospect = "Prospect"
    val position = "Pos"
    val school = "School"
    val need = "Need"
    val recent = "Latest picks"
    val draft = "Draft"
    val simToYou = "Sim to your pick"
    val simNext = "Next pick"
    val trade = "Trade"
    val results = "See your grades"
    val drafted = "Drafted"
    val chooseProspect = "Tap a prospect, then draft him."

    val offerFrom = "Offer from"
    val theyGive = "They give"
    val theyGet = "They get"
    val accept = "Accept"
    val decline = "Decline"

    val tradeWith = "Trade with"
    val youGive = "You give"
    val youGet = "You get"
    val sendTo = "Send to"
    val sends = "send"
    val asset = "Asset"
    val legal = "Legal under both caps and rosters."
    val even = "Even in a neutral count"
    val forYou = "for you in a neutral count"
    val forThem = "for them in a neutral count"
    val accepted = "Accepted"
    val declined = "Declined"
    val counter = "Their counter"
    val acceptCounter = "Take their counter"
    val nothingChosen = "Choose what each side sends."
    val answerOnSend = "Their answer comes when you send it."

    val gradesTitle = "Grades"
    val percentile = "Better than"
    val ofDrafts = "of computer drafts for this club"
    val partsPicks = "Picks"
    val partsTrades = "Trades"
    val partsCap = "Cap"
    val rosterValue = "Roster value"
    val capChange = "Cap change"
    val vsSlot = "Vs slot"
    val fit = "Fit"
    val grade = "Grade"
    val tradeGain = "Their count"
    val neutralGain = "Neutral"
    val noTrades = "No trades made."
    val newDraft = "New draft"
    val gradesWaiting = "Grades come once your last pick is in."

    val high = "High"
    val medium = "Med"
    val low = "Low"

    private const val MILLION = 1_000_000.0

    /** A need level as its cell: High, Med, Low. */
    fun level(level: NFLDraftNeedLevel): String =
        when (level) {
            NFLDraftNeedLevel.high -> high
            NFLDraftNeedLevel.medium -> medium
            NFLDraftNeedLevel.low -> low
            NFLDraftNeedLevel.unknown_default_open_api -> ""
        }

    /** Dollars on the cap in millions: "$81.0M", "-$3.0M". */
    fun money(dollars: Long): String {
        val sign = if (dollars < 0) "-" else ""
        return sign + "$" + String.format(Locale.US, "%.1f", abs(dollars) / MILLION) + "M"
    }

    /** A change in dollars, signed: "+$4.1M", "-$2.0M", "$0.0M". */
    fun moneyChange(dollars: Long): String = (if (dollars > 0) "+" else "") + money(dollars)

    /** A traded player's bonus that stays behind: "$6.0M dead money if traded". */
    fun deadIfTraded(dollars: Long): String = "${money(dollars)} dead money if traded"

    /** Value points, one decimal, signed: "+3.2", "-1.0", "0.0". */
    fun points(value: Double): String {
        val rounded = tenths(value)
        return (if (rounded.signum() > 0) "+" else "") + rounded.toPlainString()
    }

    /** The neutral read of an offer being drafted: even, or who it leans to by how much. */
    fun balance(value: Double): String {
        val rounded = tenths(value)
        return when (rounded.signum()) {
            0 -> even
            1 -> "${rounded.toPlainString()} $forYou"
            else -> "${rounded.negate().toPlainString()} $forThem"
        }
    }

    /** A whole number, half up: "78". */
    fun whole(value: Double): String = BigDecimal.valueOf(value).setScale(0, RoundingMode.HALF_UP).toPlainString()

    /** One decimal, half up on the decimal the API wrote rather than its binary double. */
    private fun tenths(value: Double): BigDecimal = BigDecimal.valueOf(value).setScale(1, RoundingMode.HALF_UP)

    /** A pick in the draft: "1.06", the round and the pick in it. */
    fun slot(
        round: Int,
        pickInRound: Int,
    ): String = "$round." + pickInRound.toString().padStart(2, '0')

    /** A pick by its season and round: "2028 round 1", "2028 round 2, Jets'" when it came from another club than
     * its holder. */
    fun pickAsset(
        asset: NFLDraftAsset,
        holder: String,
    ): String {
        val base = "${asset.season ?: ""} ${roundOf.lowercase()} ${asset.round ?: ""}".trim()
        val original = asset.originalTeam
        return if (original == null || original == holder) base else "$base, ${NflDraftClubs.nickname(original)}'"
    }
}
