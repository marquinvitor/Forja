import java.util.Locale

const val INVALID_COMMAND_MSG: String = "fail: invalid command"
const val PINEAPPLE_NOT_FOUND_MSG: String = "fail: abacaxi nao encontrado"
const val DUPLICATE_PINEAPPLE_MSG: String = "fail: abacaxi com esse nome ja existe"
const val INVALID_BASE_PRICE_MSG: String = "fail: preco base invalido"
const val INVALID_WEIGHT_MSG: String = "fail: peso deve ser maior que zero"

abstract class Pineapple(name: String = "", basePrice: Double = 0.0) {
    private var name: String = name
    private var basePrice: Double = basePrice

    fun getName(): String {
        return this.name
    }

    fun getBasePrice(): Double {
        return this.basePrice
    }

    abstract fun calculatePrice(weight: Double): Double

    abstract fun getType(): String

    override fun toString(): String {
        return String.format(Locale.US, "- %s: %s, base: %.2f", this.name, this.getType(), this.basePrice)
    }
}

class Perola(name: String = "", basePrice: Double = 0.0) : Pineapple(name, basePrice) {
    override fun calculatePrice(weight: Double): Double {
        if (weight <= 0.0) {
            throw IllegalArgumentException(INVALID_WEIGHT_MSG)
        }
        return (this.getBasePrice() + 1.0) * weight
    }

    override fun getType(): String {
        return "Perola"
    }
}

class Hawai(name: String = "", basePrice: Double = 0.0) : Pineapple(name, basePrice) {
    override fun calculatePrice(weight: Double): Double {
        if (weight <= 0.0) {
            throw IllegalArgumentException(INVALID_WEIGHT_MSG)
        }
        return (this.getBasePrice() * weight) + 2.0
    }

    override fun getType(): String {
        return "Hawai"
    }
}

class Store {
    private val pineapples: MutableList<Pineapple> = mutableListOf()

    fun addPineapple(pineapple: Pineapple): Unit {
        if (pineapple.getBasePrice() <= 0.0) {
            throw IllegalArgumentException(INVALID_BASE_PRICE_MSG)
        }
        for (p: Pineapple in this.pineapples) {
            if (p.getName() == pineapple.getName()) {
                throw IllegalArgumentException(DUPLICATE_PINEAPPLE_MSG)
            }
        }
        this.pineapples.add(pineapple)
    }

    fun getPineapple(name: String): Pineapple? {
        for (p: Pineapple in this.pineapples) {
            if (p.getName() == name) {
                return p
            }
        }
        return null
    }

    fun getAll(): List<Pineapple> {
        return this.pineapples
    }

    fun clear(): Unit {
        this.pineapples.clear()
    }
}

fun main(): Unit {
    val store: Store = Store()

    while (true) {
        val line: String = readLine() ?: break
        println("$" + line)

        val parts: List<String> = line.trim().split(Regex("\\s+"))
        when (parts[0]) {
            "end" -> break
            "init" -> store.clear()
            "add_perola" -> {
                try {
                    store.addPineapple(Perola(parts[1], parts[2].toDouble()))
                } catch (e: IllegalArgumentException) {
                    println(e.message)
                }
            }
            "add_hawai" -> {
                try {
                    store.addPineapple(Hawai(parts[1], parts[2].toDouble()))
                } catch (e: IllegalArgumentException) {
                    println(e.message)
                }
            }
            "show" -> {
                for (pineapple: Pineapple in store.getAll()) {
                    println(pineapple)
                }
            }
            "calculate" -> {
                try {
                    val pineapple: Pineapple? = store.getPineapple(parts[1])
                    if (pineapple == null) {
                        println(PINEAPPLE_NOT_FOUND_MSG)
                    } else {
                        val weight: Double = parts[2].toDouble()
                        val total: Double = pineapple.calculatePrice(weight)
                        println(String.format(Locale.US, "- %s: %.2f", pineapple.getName(), total))
                    }
                } catch (e: IllegalArgumentException) {
                    println(e.message)
                }
            }
            else -> println(INVALID_COMMAND_MSG)
        }
    }
}