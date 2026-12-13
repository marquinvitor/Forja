const val INVALID_INDEX_MSG: String = "fail: invalid index"
const val POSITION_BUSY_MSG: String = "fail: position busy"
const val EMPTY_POSITION_MSG: String = "fail: empty position"
const val INVALID_COMMAND_MSG: String = "fail: invalid command"

class Contact(name: String, number: String) {
    private var name: String = ""
    private var number: String = ""

    init {
        // TODO: inicialize os atributos
    }

    fun getName(): String {
        TODO("retorne o nome do contato")
    }

    fun getNumber(): String {
        TODO("retorne o telefone do contato")
    }

    fun setName(name: String): Unit {
        TODO("atualize o nome do contato")
    }

    fun setNumber(number: String): Unit {
        TODO("atualize o telefone do contato")
    }

    override fun toString(): String {
        TODO("retorne a representacao textual no formato nome:numero")
    }
}

class CellPhone {
    companion object {
        const val CAPACITY: Int = 10
    }

    private val contacts: Array<Contact?> = arrayOfNulls<Contact>(CAPACITY)

    fun getCapacity(): Int {
        TODO("retorne a capacidade fixa de contatos")
    }

    fun getContact(index: Int): Contact? {
        TODO("retorne o contato na posicao especificada ou null se vazio ou indice invalido")
    }

    fun addContact(index: Int, name: String, number: String): Boolean {
        TODO("adicione o contato na posicao se o indice for valido e a posicao estiver vazia")
    }

    fun removeContact(index: Int): Boolean {
        TODO("remova o contato da posicao se o indice for valido e a posicao estiver ocupada")
    }

    fun updateContact(index: Int, name: String, number: String): Boolean {
        TODO("atualize o contato existente na posicao indicada")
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