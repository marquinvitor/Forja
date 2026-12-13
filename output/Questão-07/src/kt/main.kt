const val INVALID_INDEX_MSG: String = "fail: invalid index"
const val POSITION_BUSY_MSG: String = "fail: position busy"
const val EMPTY_POSITION_MSG: String = "fail: empty position"
const val INVALID_COMMAND_MSG: String = "fail: invalid command"

class Contact(name: String, number: String) {
    private var name: String = ""
    private var number: String = ""

    init {
        this.name = name
        this.number = number
    }

    fun getName(): String {
        return this.name
    }

    fun getNumber(): String {
        return this.number
    }

    fun setName(name: String): Unit {
        this.name = name
    }

    fun setNumber(number: String): Unit {
        this.number = number
    }

    override fun toString(): String {
        return "${this.name}:${this.number}"
    }
}

class CellPhone {
    companion object {
        const val CAPACITY: Int = 10
    }

    private val contacts: Array<Contact?> = arrayOfNulls<Contact>(CAPACITY)

    private fun isValidIndex(index: Int): Boolean {
        return index in 0 until CAPACITY
    }

    fun getCapacity(): Int {
        return CAPACITY
    }

    fun getContact(index: Int): Contact? {
        if (!isValidIndex(index)) {
            return null
        }
        return this.contacts[index]
    }

    fun addContact(index: Int, name: String, number: String): Boolean {
        if (!isValidIndex(index)) {
            return false
        }
        if (this.contacts[index] != null) {
            return false
        }
        this.contacts[index] = Contact(name, number)
        return true
    }

    fun removeContact(index: Int): Boolean {
        if (!isValidIndex(index)) {
            return false
        }
        if (this.contacts[index] == null) {
            return false
        }
        this.contacts[index] = null
        return true
    }

    fun updateContact(index: Int, name: String, number: String): Boolean {
        if (!isValidIndex(index)) {
            return false
        }
        val contact: Contact? = this.contacts[index]
        if (contact == null) {
            return false
        }
        contact.setName(name)
        contact.setNumber(number)
        return true
    }
}

fun main(): Unit {
    val phone: CellPhone = CellPhone()

    while (true) {
        val line: String = readLine() ?: break
        println("$" + line)

        val parts: List<String> = line.trim().split(Regex("\\s+"))
        when (parts[0]) {
            "end" -> break
            "show" -> {
                for (i: Int in 0 until phone.getCapacity()) {
                    val contact: Contact? = phone.getContact(i)
                    if (contact != null) {
                        println("$i: $contact")
                    } else {
                        println("$i: -")
                    }
                }
            }
            "add" -> {
                val index: Int = parts[1].toInt()
                val name: String = parts[2]
                val number: String = parts[3]
                if (index < 0 || index >= phone.getCapacity()) {
                    println(INVALID_INDEX_MSG)
                } else if (!phone.addContact(index, name, number)) {
                    println(POSITION_BUSY_MSG)
                }
            }
            "rm" -> {
                val index: Int = parts[1].toInt()
                if (index < 0 || index >= phone.getCapacity()) {
                    println(INVALID_INDEX_MSG)
                } else if (!phone.removeContact(index)) {
                    println(EMPTY_POSITION_MSG)
                }
            }
            "update" -> {
                val index: Int = parts[1].toInt()
                val name: String = parts[2]
                val number: String = parts[3]
                if (index < 0 || index >= phone.getCapacity()) {
                    println(INVALID_INDEX_MSG)
                } else if (!phone.updateContact(index, name, number)) {
                    println(EMPTY_POSITION_MSG)
                }
            }
            else -> println(INVALID_COMMAND_MSG)
        }
    }
}